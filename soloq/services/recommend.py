"""Suggestions from the radios of songs: for Home from those played and liked most, for a playlist from its own."""

from __future__ import annotations

import logging
import re
import threading
import time
from collections import Counter, defaultdict
from collections.abc import Collection
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ..core import text
from ..core.events import EventHub
from ..data.history import History
from ..data.library import Library
from ..data.playlists import Playlists, suggestions_name
from .errors import OnlineError
from .ytmusic import YouTubeMusic

Json = dict[str, Any]

_CACHE = "recommendations"
_MAX_AGE = 12 * 3600
_RETRY_AFTER = 300  # seconds between attempts while YouTube can't be reached
_RESULTS = 24
_PER_ARTIST = 2
_RADIO_LENGTH = 49

_PLAYLIST_MAX_AGE = 24 * 3600
_PLAYLIST_SEEDS = 5
_PLAYLIST_RESULTS = 30
_PLAYLIST_ENOUGH = 8  # with fewer left it is time for new ones
_PER_FAVOURITE = 6  # songs per artist when the playlist itself is by one or two artists
_REMEMBERED = 400  # earlier suggestions that a refresh doesn't repeat

_CREDITS = re.compile(r"\s*[,&]\s*|\s+x\s+", re.IGNORECASE)

log = logging.getLogger("soloq.recommendations")


class Recommendations:
    def __init__(
        self, history: History, library: Library, playlists: Playlists, yt: YouTubeMusic, events: EventHub
    ) -> None:
        self._history = history
        self._library = library
        self._playlists = playlists
        self._yt = yt
        self._events = events
        self._lock = threading.Lock()
        self._refreshing = False
        self._failed_at: float | None = None

    def get(self) -> Json:
        """What is known now. Newer results arrive as a `recommendations` event."""
        seeds = self._history.seeds()
        if not seeds:
            return {"tracks": [], "basedOn": [], "updated": None}
        cached = self._history.cached(_CACHE)
        value, created = cached if cached else ({}, 0)
        if time.time() - created > _MAX_AGE or value.get("seeds") != _ids(seeds):
            self._refresh_later()
        return self._public(value, created or None)

    def _refresh_later(self) -> None:
        with self._lock:
            waiting = self._failed_at is not None and time.monotonic() - self._failed_at < _RETRY_AFTER
            if self._refreshing or waiting:
                return
            self._refreshing = True
        threading.Thread(target=self._refresh, name="recommendations", daemon=True).start()

    def _refresh(self) -> None:
        failed = True
        try:
            seeds = self._history.seeds()
            radios = []
            for seed in seeds:
                try:
                    radios.append(self._yt.radio(seed["video_id"], _RADIO_LENGTH))
                except OnlineError as error:
                    log.info("No radio for %s: %s", seed["video_id"], error)
            failed = not radios
            # The history may have been cleared while the radios were loading.
            if radios and self._history.seeds():
                value = {
                    "tracks": rank(radios, *self._library.known_songs()),
                    "basedOn": [seed["artist"] for seed in seeds],
                    "seeds": _ids(seeds),
                }
                self._history.store(_CACHE, value)
                self._events.publish("recommendations", self._public(value, int(time.time())))
        except Exception:
            log.exception("Refreshing recommendations failed")
        finally:
            with self._lock:
                self._refreshing = False
                self._failed_at = time.monotonic() if failed else None

    def _public(self, value: Json, updated: int | None) -> Json:
        """Songs downloaded since the last refresh are no longer suggestions."""
        videos, songs = self._library.known_songs()
        tracks = [t for t in value.get("tracks", []) if t["videoId"] not in videos and not songs & _keys(t)]
        return {"tracks": tracks, "basedOn": value.get("basedOn", []), "updated": updated}

    # -- one playlist ----------------------------------------------------

    def for_playlist(self, playlist_id: int, more: bool = False) -> Json:
        """Songs that go with a playlist, remembered for a day. `more` moves on to other songs of the playlist."""
        songs = self._playlists.songs(playlist_id)
        if not songs:
            return {"tracks": [], "basedOn": []}
        name = suggestions_name(playlist_id)
        value, created = self._history.cached(name) or ({}, 0)
        left = _outside(value.get("tracks", []), songs)
        ours = bool(value) and set(value["seeds"]) <= {song["video_id"] for song in songs}
        enough = len(left) >= min(_PLAYLIST_ENOUGH, len(value.get("tracks", [])))
        if ours and enough and not more and time.time() - created < _PLAYLIST_MAX_AGE:
            return {"tracks": left, "basedOn": value["basedOn"]}
        try:
            value = self._suggest(songs, value if ours else {})
        except OnlineError:
            if more or not ours or not left:
                raise
            return {"tracks": left, "basedOn": value["basedOn"]}  # yesterday's are better than none
        if self._playlists.songs(playlist_id):  # it may have been deleted in the meantime
            self._history.store(name, value)
        return {"tracks": value["tracks"], "basedOn": value["basedOn"]}

    def _suggest(self, songs: list[Json], before: Json) -> Json:
        order = seeds_of(songs)
        used = set(before.get("used", ()))
        seeds = [song for song in order if song["video_id"] not in used][:_PLAYLIST_SEEDS]
        if len(seeds) < _PLAYLIST_SEEDS:  # once around: fill up from the start
            used = set()
            seeds += [song for song in order if song not in seeds][: _PLAYLIST_SEEDS - len(seeds)]
        with ThreadPoolExecutor(len(seeds)) as pool:
            asked = [(seed, pool.submit(self._yt.radio, seed["video_id"], _RADIO_LENGTH)) for seed in seeds]
        errors = [error for _, job in asked if (error := job.exception())]
        for error in errors:
            if not isinstance(error, OnlineError):
                raise error
        if len(errors) == len(asked):
            raise errors[0]
        heard = [(seed, job.result()) for seed, job in asked if not job.exception()]

        videos, keys = self._library.known_songs()
        found = [
            track
            for track in agreed([radio for _, radio in heard], *_known(songs))
            # The same song from another upload would be a duplicate; the very same video only has to be added.
            if track["videoId"] in videos or not keys & _keys(track)
        ]
        shown = before.get("shown", [])
        fresh = [track for track in found if not _keys(track) & set(shown)]
        if len(fresh) < _PLAYLIST_ENOUGH:
            fresh, shown = found, []
        artists = {_artist_of(song) for song in songs}
        tracks = pick(
            fresh, _PLAYLIST_RESULTS, _PER_FAVOURITE if len(artists) < 3 else _PER_ARTIST,
            owned=videos, most_owned=_PLAYLIST_RESULTS // 3,
        )  # fmt: skip
        return {
            "tracks": tracks,
            "basedOn": list(dict.fromkeys(seed["artist"] for seed, _ in heard)),
            "seeds": [seed["video_id"] for seed in seeds],
            "used": sorted(used | {seed["video_id"] for seed in seeds}),
            "shown": [*shown, *(text.song_key(track["title"], track["artists"][0]["name"]) for track in tracks)][-_REMEMBERED:],
        }


def seeds_of(songs: list[Json]) -> list[Json]:
    """All songs of a playlist, those that describe it best first and every artist once before anyone comes again."""
    by_artist: dict[str, list[Json]] = defaultdict(list)
    for song in songs:
        by_artist[_artist_of(song)].append(song)

    def fondness(song: Json) -> int:
        return min(song["plays"], 10) + (5 if song["liked"] else 0)

    turns = [sorted(group, key=fondness, reverse=True) for group in by_artist.values()]
    # Artists with many songs in the playlist say more about it than a single guest.
    turns.sort(key=lambda group: len(group) + sum(map(fondness, group)), reverse=True)
    longest = max(map(len, turns), default=0)
    return [group[turn] for turn in range(longest) for group in turns if turn < len(group)]


def _artist_of(song: Json) -> str:
    return song["key"].rpartition("|")[2]


def _known(songs: list[Json]) -> tuple[set[str], set[str]]:
    return {song["video_id"] for song in songs}, {song["key"] for song in songs}


def _outside(tracks: list[Json], songs: list[Json]) -> list[Json]:
    """The suggestions that are not in the playlist by now."""
    videos, keys = _known(songs)
    return [track for track in tracks if track["videoId"] not in videos and not keys & _keys(track)]


def rank(radios: list[list[Json]], known_videos: set[str], known_songs: set[str]) -> list[Json]:
    return pick(agreed(radios, known_videos, known_songs), _RESULTS, _PER_ARTIST)


def agreed(radios: list[list[Json]], known_videos: set[str], known_songs: set[str]) -> list[Json]:
    """Songs that several radios agree on come first, then those that appear early."""
    found: dict[str, Json] = {}
    positions: dict[str, list[int]] = {}
    for radio in radios:
        seen: set[str] = set()
        for position, track in enumerate(radio):
            keys = _keys(track)
            if not track["available"] or not keys or track["videoId"] in known_videos or known_songs & keys:
                continue
            key = text.song_key(track["title"], track["artists"][0]["name"])
            if key in seen:
                continue
            seen.add(key)
            found.setdefault(key, track)
            positions.setdefault(key, []).append(position)
    order = sorted(found, key=lambda key: (-len(positions[key]), sum(positions[key]) / len(positions[key])))
    return [found[key] for key in order]


def pick(
    tracks: list[Json], limit: int, per_artist: int, owned: Collection[str] = (), most_owned: int | None = None
) -> list[Json]:
    """The first `limit` songs without too many by one artist, or too many of the `owned` videos."""
    picked: list[Json] = []
    count: Counter[str] = Counter()
    from_library = 0
    for track in tracks:
        artist = text.key(track["artists"][0]["name"])
        is_owned = track["videoId"] in owned
        if count[artist] >= per_artist or (is_owned and from_library == most_owned):
            continue
        count[artist] += 1
        from_library += is_owned
        picked.append(track)
        if len(picked) == limit:
            break
    return picked


def _keys(track: Json) -> set[str]:
    """Every name the song may have in the library, also when it is a video called "Artist & Guest - Title"."""
    title, artists = track["title"], [artist["name"] for artist in track["artists"]]
    keys = {text.song_key(title, artist) for artist in artists}
    if artists:
        credits, plain = text.split_video_title(title, artists[0])
        keys |= {text.song_key(plain, artist) for artist in (*artists, *_CREDITS.split(credits)) if artist.strip()}
    return keys


def _ids(seeds: list[Json]) -> list[str]:
    return sorted(seed["video_id"] for seed in seeds)
