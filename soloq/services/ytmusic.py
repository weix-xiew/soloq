"""YouTube Music through ytmusicapi, without an account.

Answers are cached for ten minutes and shared between callers: treat them as read-only.
"""

from __future__ import annotations

import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import TYPE_CHECKING, Any

import requests

from ..core import text
from . import shapes, ytdlp
from .errors import OnlineError, limited, offline

if TYPE_CHECKING:
    from ytmusicapi import YTMusic

Json = dict[str, Any]

_TTL_SECONDS = 600
_MAX_CACHED = 256
_TIMEOUT_SECONDS = 15
_ARTIST_SONGS = 50
_QUEUE = 100  # songs YouTube Music describes in one answer
_SHAPES = {"songs": shapes.track, "artists": shapes.artist, "albums": shapes.album, "playlists": shapes.playlist}
_ARTIST_MISSING = "This artist isn't on YouTube Music."
_SPACED_DASH = re.compile(r"\s[-–—]\s")
_GUESTS = re.compile(r"\s*(?:,|&|\bfeat\.?|\bft\.?|\bfeaturing\b|\bx\b)\s", re.IGNORECASE)


class YouTubeMusic:
    def __init__(self) -> None:
        self._client: YTMusic | None = None
        self._client_lock = threading.Lock()
        self._cache: OrderedDict[Hashable, tuple[float, Any]] = OrderedDict()
        self._cache_lock = threading.Lock()

    # -- reading ---------------------------------------------------------

    def search(self, q: str, type: str = "all") -> Json:
        """Unfiltered search leaves out artists and albums of songs, so "all" is four filtered searches."""
        q = " ".join(q.split())
        found: Json = {name: [] for name in _SHAPES}
        if not q:
            return found
        if type != "all":
            if type not in _SHAPES:
                raise OnlineError("invalid", "Unknown kind of search.")
            return {**found, type: self._search(q, type, 40)}
        with ThreadPoolExecutor(len(_SHAPES)) as pool:
            jobs = {name: pool.submit(self._search, q, name, 20) for name in _SHAPES}
        errors = [error for job in jobs.values() if (error := job.exception())]
        if len(errors) == len(jobs):
            raise errors[0]
        return {name: [] if job.exception() else job.result() for name, job in jobs.items()}

    def _search(self, q: str, kind: str, limit: int) -> list[Json]:
        def load() -> list[Json]:
            raw = self._ask(lambda client: client.search(q, filter=kind, limit=limit))
            found = [_SHAPES[kind](item) for item in raw]
            return [item for item in found if item.get("id") or item.get("videoId")]

        return self._cached(("search", q.casefold(), kind, limit), load)

    def suggest(self, q: str) -> list[str]:
        q = " ".join(q.split())
        if not q:
            return []
        return self._cached(("suggest", q.casefold()), lambda: self._ask(lambda client: client.get_search_suggestions(q)))

    def artist(self, id: str) -> Json:
        return self._cached(("artist", id), lambda: self._artist(id))

    def album(self, id: str) -> Json:
        return self._cached(("album", id), lambda: self._album(id))

    def playlist(self, id: str) -> Json:
        return self._cached(("playlist", id), lambda: self._playlist(id))

    def track(self, video_id: str) -> Json:
        return self._cached(("track", video_id), lambda: self._track(video_id))

    def songs(self, video_ids: list[str]) -> list[Json]:
        """Many songs at once, in the given order. Those that no longer exist come back as not available."""
        ids = list(dict.fromkeys(video_ids))
        with ThreadPoolExecutor(4) as pool:
            parts = pool.map(self._queue, [ids[at : at + _QUEUE] for at in range(0, len(ids), _QUEUE)])
            known = {track["videoId"]: track for part in parts for track in part}
            # What YouTube Music doesn't count as music is missing from its answer, but can still be asked for alone.
            known.update(pool.map(self._alone, [id for id in ids if id not in known]))
        return [known[id] for id in ids]

    def _queue(self, ids: list[str]) -> list[Json]:
        from ytmusicapi.parsers.watch import parse_watch_playlist

        try:
            raw = self._ask(lambda client: client._send_request("music/get_queue", {"videoIds": ids}), missing="")
        except OnlineError as error:
            if error.code != "not_found":
                raise
        else:
            found = self._ask(lambda _: parse_watch_playlist([row["content"] for row in raw["queueDatas"]]))
            return [track for track in map(shapes.track, found) if track["videoId"] in ids]
        if len(ids) == 1:
            return []
        half = len(ids) // 2  # a single unknown id spoils the whole answer
        return self._queue(ids[:half]) + self._queue(ids[half:])

    def _alone(self, id: str) -> tuple[str, Json]:
        try:
            return id, self.track(id)
        except OnlineError as error:
            if error.code != "not_found":
                raise
            return id, {**shapes.track({"videoId": id, "title": "Song no longer on YouTube"}), "available": False}

    def lyrics(self, video_id: str) -> Json | None:
        """See `Lyrics.get`. Not safe while another thread uses the same client."""
        page = self._ask(lambda client: client.get_watch_playlist(videoId=video_id, limit=1), missing="").get("lyrics")
        if not page:
            return None
        raw = self._ask(lambda client: client.get_lyrics(page, timestamps=True), missing="")
        if not raw or not raw.get("lyrics"):
            return None
        source = (raw.get("source") or "").removeprefix("Source: ") or "YouTube Music"
        if raw.get("hasTimestamps"):
            lines = [
                [line.start_time / 1000, "" if line.text.strip() in ("♪", "") else line.text.strip(), line.end_time / 1000 if line.end_time else None, None]
                for line in raw["lyrics"]
            ]
            return {"synced": True, "lines": lines, "source": source}
        return {"synced": False, "lines": [[None, line.strip(), None, None] for line in raw["lyrics"].strip().splitlines()], "source": source}

    def recordings(self, title: str, artists: list[str]) -> list[Json]:
        """Songs with this title by one of these artists: the same song from other albums and uploads."""
        names = {text.key(name) for name in artists}
        same = text.key(title)
        found = self._search(f"{artists[0]} {title}", "songs", 20)
        return [
            track for track in found
            if text.key(text.plain_title(track["title"])) == same and names & {text.key(artist["name"]) for artist in track["artists"]}
        ]  # fmt: skip

    def uploads(self, title: str, artists: list[str]) -> list[Json]:
        """Videos of this song, whoever put them on YouTube."""

        def load() -> list[Json]:
            raw = self._ask(lambda client: client.search(f"{artists[0]} {title}", filter="videos", limit=20))
            return [track for item in raw if (track := shapes.track(item))["videoId"]]

        names = [f" {key} " for name in artists if (key := text.key(name))]
        same = f" {text.key(title)} "
        found = []
        for track in self._cached(("uploads", title.casefold(), artists[0].casefold()), load):
            said = f" {text.key(track['title'])} "
            by = said + " ".join(f" {text.key(artist['name'])} " for artist in track["artists"])
            if same in said and any(name in by for name in names):
                found.append(track)
        return found

    def radio(self, video_id: str, limit: int = 25) -> list[Json]:
        def load() -> list[Json]:
            raw = self._ask(lambda client: client.get_watch_playlist(videoId=video_id, radio=True, limit=limit + 1))
            return [track for track in map(shapes.track, raw["tracks"]) if track["videoId"] != video_id]

        return self._cached(("radio", video_id, limit), load)[:limit]

    def artist_image(self, artist_id: str) -> str | None:
        def load() -> str | None:
            raw = self._ask(lambda client: client.get_artist(artist_id), missing=_ARTIST_MISSING)
            image = shapes.thumb(raw.get("thumbnails"))
            return image if shapes.is_google_image(image) else None

        return self._cached(("artist image", artist_id), load)

    def album_id(self, playlist_id: str) -> str | None:
        """The album page behind an OLAK5uy_ playlist."""
        return self._cached(("album id", playlist_id), lambda: self._ask(lambda client: client.get_album_browse_id(playlist_id)))

    def channel_id(self, address: str) -> str:
        """The channel behind "@name", "c/name" or "user/name"."""

        def load() -> str:
            found = ytdlp.channel_id(address)
            if not found:
                raise OnlineError("not_found", "This channel doesn't exist on YouTube.")
            return found

        return self._cached(("channel", address.casefold()), load)

    # -- pages -----------------------------------------------------------

    def _artist(self, id: str) -> Json:
        try:
            raw = self._ask(lambda client: client.get_artist(id), missing=_ARTIST_MISSING)
        except OnlineError as error:
            if error.code != "not_found":
                raise
            return self._channel(id)
        listeners, subscribers = raw.get("monthlyListeners"), raw.get("subscribers")
        credit = [{"name": raw.get("name") or "", "id": id}]
        # The page itself shows five songs and ten albums; the rest is one request away each.
        with ThreadPoolExecutor(3) as pool:
            songs = pool.submit(self._artist_songs, raw.get("songs") or {})
            albums = pool.submit(self._artist_albums, raw.get("albums") or {}, credit, "Album")
            singles = pool.submit(self._artist_albums, raw.get("singles") or {}, credit, "Single")
        return {
            "id": id,
            "name": credit[0]["name"],
            "thumb": shapes.thumb(raw.get("thumbnails")),
            "subtitle": f"{listeners} monthly listeners" if listeners else f"{subscribers} subscribers" if subscribers else "Artist",
            "songs": songs.result(),
            "albums": albums.result(),
            "singles": singles.result(),
        }

    def _artist_songs(self, section: Json) -> list[Json]:
        songs = section.get("results") or []
        if section.get("browseId"):
            try:
                more = self._ask(lambda client: client.get_playlist(section["browseId"], limit=_ARTIST_SONGS))["tracks"]
                songs = more if len(more) > len(songs) else songs
            except OnlineError:
                pass  # the short list is still worth showing
        return [track for track in map(shapes.track, songs) if track["available"]][:_ARTIST_SONGS]

    def _artist_albums(self, section: Json, artists: list[Json], kind: str) -> list[Json]:
        albums = section.get("results") or []
        if section.get("browseId") and section.get("params"):
            try:
                albums = self._ask(lambda client: client.get_artist_albums(section["browseId"], section["params"])) or albums
            except OnlineError:
                pass
        return [album for raw in albums if (album := shapes.album(raw, artists=artists, kind=kind))["id"]]

    def _channel(self, id: str) -> Json:
        """An ordinary channel: no albums, but its videos can be listed."""
        raw = self._ask(lambda client: client.get_user(id), missing=_ARTIST_MISSING)
        name = raw.get("name") or ""
        videos = map(shapes.track, (raw.get("videos") or {}).get("results") or [])
        songs = [{**video, "artists": video["artists"] or [{"name": name, "id": id}]} for video in videos if video["available"]]
        if not songs:
            raise OnlineError("not_found", "This channel has no music on YouTube Music.")
        return {
            "id": id,
            "name": name,
            "thumb": shapes.thumb(raw.get("thumbnails")) or songs[0]["thumb"],
            "subtitle": "Channel",
            "songs": songs,
            "albums": [],
            "singles": [],
        }

    def _album(self, id: str) -> Json:
        raw = self._ask(lambda client: client.get_album(id), missing="This album isn't on YouTube Music.")
        page = shapes.album({**raw, "browseId": id}, artists=[{"name": "Various Artists", "id": None}])
        return {**page, "tracks": [shapes.track(track, album=page) for track in raw.get("tracks") or []]}

    def _playlist(self, id: str) -> Json:
        if id.startswith("RD") and not id.startswith("RDCLAK"):
            return self._mix(id)
        raw: Json = {}
        failure: OnlineError | None = None
        try:
            raw = self._ask(
                lambda client: client.get_playlist(id, limit=None),
                missing="This playlist doesn't exist or is private. Make it public or unlisted on YouTube first.",
            )
        except OnlineError as error:
            if error.code == "offline":
                raise
            failure = error
        tracks = [shapes.track(item) for item in raw.get("tracks") or []]
        author, title, image = shapes.names(raw.get("author")), raw.get("title"), shapes.thumb(raw.get("thumbnails"))
        expected = shapes.number(raw.get("trackCount")) or 0
        if failure or len(tracks) < expected or not all(track["available"] for track in tracks):
            # YouTube Music greys out everything it doesn't consider music; plain YouTube lists it.
            try:
                plain = ytdlp.list_playlist(id)
            except OnlineError:
                if failure:
                    raise failure from None
            else:
                tracks = _merge(plain["entries"], tracks)
                author, title = author or plain.get("uploader"), title or plain.get("title")
                image = image or shapes.thumb(plain.get("thumbnails"))
        return {
            "id": id,
            "title": title or "Playlist",
            "author": author,
            "thumb": image or next((track["thumb"] for track in tracks if track["thumb"]), None),
            "count": len(tracks),
            "tracks": tracks,
        }

    def _mix(self, id: str) -> Json:
        """Mixes are generated on the spot and have no page of their own."""
        raw = self._ask(
            lambda client: client.get_watch_playlist(playlistId=id, limit=100),
            missing="This mix isn't available without a YouTube account.",
        )
        tracks = [shapes.track(track) for track in raw["tracks"]]
        return {
            "id": id,
            "title": f"{tracks[0]['title']} mix" if tracks else "YouTube mix",
            "author": "YouTube",
            "thumb": tracks[0]["thumb"] if tracks else None,
            "count": len(tracks),
            "tracks": tracks,
        }

    # -- one video -------------------------------------------------------

    def _track(self, video_id: str) -> Json:
        raw = self._watch_entry(video_id) or self._video_details(video_id)
        track = shapes.track(raw)
        if track["album"]:
            return track
        counterpart = raw.get("counterpart")
        if counterpart and (audio := shapes.track(counterpart))["album"]:
            return _filled(track, audio)

        is_music = raw.get("videoType") not in (None, "MUSIC_VIDEO_TYPE_UGC", "MUSIC_VIDEO_TYPE_PODCAST_EPISODE")
        channel = track["artists"][0]["name"] if track["artists"] else ""
        artist, title = text.split_video_title(track["title"], channel)
        guesses = [(artist, title), (title, artist)]
        if is_music and channel:
            guesses.insert(0, (channel, text.clean_title(track["title"])))
        song = self._same_song(guesses)
        if song:
            return _filled(track, song)
        if is_music and channel:
            return {**track, "title": text.clean_title(track["title"])}
        return {**track, **_plain_names(track["title"], channel)}

    def _watch_entry(self, video_id: str) -> Json | None:
        try:
            raw = self._ask(lambda client: client.get_watch_playlist(videoId=video_id, limit=1), missing="")
        except OnlineError as error:
            if error.code == "not_found":
                return None
            raise
        for entry in raw["tracks"]:
            counterpart = entry.get("counterpart") or {}
            if entry["videoId"] == video_id:
                return entry
            if counterpart.get("videoId") == video_id:
                return {**counterpart, "counterpart": entry}
        return None

    def _video_details(self, video_id: str) -> Json:
        missing = "This video doesn't exist, was removed or is private."
        details = self._ask(lambda client: client.get_song(video_id), missing=missing).get("videoDetails")
        if not details or not details.get("title"):
            raise OnlineError("not_found", missing)
        return {
            "videoId": video_id,
            "title": details["title"],
            "artists": [{"name": details.get("author"), "id": details.get("channelId")}],
            "duration_seconds": shapes.number(details.get("lengthSeconds")),
            "thumbnails": details.get("thumbnail"),
            "videoType": details.get("musicVideoType"),
        }

    def _same_song(self, guesses: list[tuple[str, str]]) -> Json | None:
        """The album version of a video. Only an exact song key counts, so covers and remixes stay out."""
        artist, title = guesses[0]
        if not artist or not title:
            return None
        try:
            results = self._search(f"{artist} {title}", "songs", 20)
        except OnlineError as error:
            if error.code == "offline":
                raise
            return None
        for artist, title in guesses:
            wanted = {text.song_key(title, name) for name in (artist, _GUESTS.split(artist)[0]) if name}
            for song in results:
                credits = [a["name"] for a in song["artists"]]
                keys = {text.song_key(song["title"], name) for name in (*credits, " & ".join(credits), ", ".join(credits)) if name}
                if song["album"] and wanted & keys:
                    return song
        return None

    # -- plumbing --------------------------------------------------------

    def _cached(self, key: Hashable, load: Callable[[], Any]) -> Any:
        with self._cache_lock:
            hit = self._cache.get(key)
            if hit and time.monotonic() - hit[0] < _TTL_SECONDS:
                return hit[1]
        value = load()
        with self._cache_lock:
            self._cache[key] = (time.monotonic(), value)
            self._cache.move_to_end(key)
            while len(self._cache) > _MAX_CACHED:
                self._cache.popitem(last=False)
        return value

    def _connect(self) -> YTMusic:
        with self._client_lock:
            if self._client is None:
                from ytmusicapi import YTMusic

                session = requests.Session()
                session.request = partial(session.request, timeout=_TIMEOUT_SECONDS)
                client = YTMusic(requests_session=session)
                _ = client.base_headers  # fetches the visitor id now, not in four threads at once
                self._client = client
            return self._client

    def _ask(self, question: Callable[[YTMusic], Any], missing: str | None = None) -> Any:
        """Run one ytmusicapi call and translate what goes wrong. `missing`: what to say when there is no such page."""
        from ytmusicapi.exceptions import YTMusicError, YTMusicServerError

        try:
            return question(self._connect())
        except (requests.ConnectionError, requests.Timeout) as error:
            raise offline("YouTube Music") from error
        except YTMusicServerError as error:
            said = str(error)
            if "HTTP 429" in said:
                raise limited() from error
            if missing is not None and re.search(r"HTTP 40[04]|No content returned", said):
                raise OnlineError("not_found", missing) from error
            raise OnlineError("youtube", "YouTube Music isn't answering right now. Try again later.") from error
        except (YTMusicError, LookupError, TypeError, AttributeError, ValueError) as error:
            # ytmusicapi reports a page without content as a lookup error in its parser.
            if missing is not None:
                raise OnlineError("not_found", missing) from error
            raise OnlineError("youtube", "YouTube Music gave an answer SoloQ doesn't understand. Try again later.") from error


def _filled(track: Json, song: Json) -> Json:
    """A video with the names, album and square cover of its audio release."""
    return {**track, **{field: song[field] for field in ("title", "artists", "album", "thumb", "year") if song[field]}}


def _plain_names(title: str, channel: str) -> Json:
    """Names for an ordinary upload. Only a spaced dash is trusted to separate the artist."""
    if _SPACED_DASH.search(text.clean_title(title)):
        artist, title = text.split_video_title(title, channel)
    else:
        artist, title = text.clean_channel(channel), text.clean_title(title)
    return {"title": title, "artists": [{"name": artist, "id": None}] if artist else []}


def _merge(entries: list[Json], known: list[Json]) -> list[Json]:
    """YouTube's own list decides what is in a playlist; YouTube Music has the better names."""
    by_id = {track["videoId"]: track for track in known if track["available"]}
    merged = []
    for entry in entries:
        video_id, title = entry.get("id"), entry.get("title") or ""
        if video_id in by_id:
            merged.append(by_id[video_id])
            continue
        raw = {"videoId": video_id, "thumbnails": entry.get("thumbnails"), "duration_seconds": entry.get("duration")}
        gone = not title or title in ("[Private video]", "[Deleted video]") or entry.get("live_status") in ("is_live", "is_upcoming")
        channel = entry.get("channel") or entry.get("uploader") or ""
        merged.append({**shapes.track(raw), **_plain_names(title, channel), "available": not gone})
    return merged
