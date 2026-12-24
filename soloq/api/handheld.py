"""What only the iPhone app asks its own core: taking over music from the computer, and listening without saving.

The app fetches the files from the computer itself and hands them over one by one. From then on they belong to the
phone: a song or playlist that is deleted or edited here isn't brought back by the next copy.
"""

from __future__ import annotations

import threading
import time
import uuid
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from starlette.routing import Route

from ..core import text
from ..services import files, mp4, ytdlp
from ..services.streams import PIECE, Streams
from ..services.errors import OnlineError
from ..services.lyrics import lyrics_name
from . import check
from .errors import ApiError
from .http import Call, route

if TYPE_CHECKING:
    from ..container import Services

_RETRIES = 3  # while one song is on its way
_KEPT = 40  # songs that were listened to and may be wanted again

Json = dict[str, Any]


class Handheld:
    def __init__(self, services: Services) -> None:
        self._services = services
        self._memory = services.history  # its cache table remembers what has been copied
        self._streams = Streams(services.paths.cache, partial(ytdlp.find_audio, m4a=True))
        self._listening = services.paths.cache / "listen"
        self._listening.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, threading.Lock] = {}
        self._lock = threading.Lock()
        self._copying = threading.Lock()

    # -- from the computer ------------------------------------------------

    def plan(self, call: Call) -> Json:
        """Compares the computer's list with what is here: `{songs, covers}` that still have to be fetched."""
        snapshot = check.fields(call.body)
        tracks, playlists = _objects(snapshot, "tracks"), _objects(snapshot, "playlists")
        artists = {a["id"]: a for a in _objects(snapshot, "artists")}
        again = snapshot.get("again") is True
        have = {t["videoId"]: t for t in self._services.library.tracks() if not t["missing"]}
        wanted = [
            t for t in tracks
            if t["videoId"] not in have and (again or not self._memory.cached(f"copied:song:{t['videoId']}"))
        ]  # fmt: skip
        self._take_likes(tracks, have)
        covers = [t.get("cover") for t in wanted] + [p.get("cover") for p in playlists]
        covers += [artists[i].get("image") for t in wanted for i in t["artistIds"] if i in artists]
        return {
            "songs": [t["id"] for t in sorted(wanted, key=lambda t: -t["added"])],
            "covers": [c for c in dict.fromkeys(covers) if c and not self._cover(c)],
        }

    def _take_likes(self, tracks: list[Json], have: dict[str, Json]) -> None:
        """The computer has already been told what was liked here, so its list is the newer one."""
        changed: list[int] = []
        for liked in (True, False):
            ids = [have[t["videoId"]]["id"] for t in tracks if t["videoId"] in have
                   and bool(t.get("liked")) is liked and (have[t["videoId"]]["liked"] is not None) is not liked]  # fmt: skip
            self._services.library.set_liked(ids, liked)
            changed += ids
        if changed:
            self._services.events.publish("library", self._services.library.bundle(changed))

    def take_cover(self, call: Call) -> None:
        body = check.fields(call.body)
        file = self._file(body)
        try:
            saved = self._services.covers.save(file.read_bytes())
        finally:
            file.unlink(missing_ok=True)
        self._memory.store(f"copied:cover:{check.name(body.get('id'), 'The cover')}", saved)

    def _cover(self, id: str | None) -> tuple[str | None, str | None]:
        known = self._memory.cached(f"copied:cover:{id}") if id else None
        return tuple(known[0]) if known and self._services.covers.path(known[0][0]) else ()

    def take_song(self, call: Call) -> Json:
        """`{track, album, artists, file}` as in the computer's list. The file is moved into the library."""
        body = check.fields(call.body)
        file = self._file(body)
        track, album = check.fields(body.get("track")), body.get("album")
        artists = _objects(body, "artists")
        meta = {
            "videoId": check.video_id(track.get("videoId")),
            "title": check.name(track.get("title"), "The title", limit=500),
            "artists": [{"name": a["name"], "id": a.get("ytId")} for a in artists] or [{"name": track["artist"], "id": None}],
            "album": {"name": album["title"], "id": album.get("ytId")} if album else None,
            "year": album.get("year") if album else None,
            "trackNo": track.get("trackNo"),
            "duration": track["duration"],
        }
        cover, color = self._cover(track.get("cover")) or (None, None)
        library = self._services.library
        with self._copying:
            folder = Path(self._services.settings["music_dir"]) / text.file_name(meta["artists"][0]["name"], "Unknown artist")
            path = files.place(file, folder, text.file_name(meta["title"], "Unknown title"), _suffix(file))
            try:
                id = library.add(
                    meta, path=path, size=path.stat().st_size, quality=track.get("quality") or "", cover=cover, color=color or track.get("color")
                )
            except BaseException:
                files.delete(path)
                raise
            library.adopt(id, added=track["added"], liked=track.get("liked"), plays=track.get("plays") or 0, last=track.get("lastPlayed"))
            for artist in library.bundle([id])["artists"]:
                image = next((self._cover(a.get("image")) for a in artists if text.key(a["name"]) == text.key(artist["name"])), ())
                if image and not artist["image"]:
                    library.set_artist_image(artist["id"], image[0])
        self._memory.store(f"copied:song:{meta['videoId']}", id)
        self._services.events.publish("library", library.bundle([id]))
        return {"id": id}

    def take_playlists(self, call: Call) -> None:
        """The computer's playlists with the songs that are here already; asked again when more have arrived."""
        snapshot = check.fields(call.body)
        source = check.name(snapshot.get("library"), "The library", limit=64)
        videos = {t["id"]: t["videoId"] for t in _objects(snapshot, "tracks")}
        ids = {t["videoId"]: t["id"] for t in self._services.library.tracks()}
        playlists = self._services.playlists
        with self._copying:
            for theirs in _objects(snapshot, "playlists"):
                name = check.name(theirs.get("name"), "The name")
                songs = [ids[v] for i in theirs["trackIds"] if (v := videos.get(i)) in ids]
                cover, color = self._cover(theirs.get("cover")) or (None, None)
                memory = f"copied:playlist:{source}:{theirs['id']}"
                known = self._memory.cached(memory)
                if known:
                    before = known[0]
                    ours = playlists.get(before["id"])
                    if ours is None or [ours["name"], ours["trackIds"]] != [before["name"], before["songs"]]:
                        continue  # deleted or edited on the phone
                    id = before["id"]
                    if [name, songs, cover] == [ours["name"], ours["trackIds"], ours["cover"]]:
                        continue
                else:
                    id = playlists.create(name)
                    ours = playlists.get(id)
                playlists.rename(id, name)
                if cover or not theirs.get("cover"):
                    playlists.set_cover(id, cover, color)
                if songs != ours["trackIds"]:
                    playlists.remove(id, ours["trackIds"])
                    playlists.add(id, songs)
                self._memory.store(memory, {"id": id, "name": name, "songs": playlists.get(id)["trackIds"]})
                self._services.events.publish("playlist", playlists.get(id))

    def take_lyrics(self, call: Call) -> None:
        """What the computer found, so that the lyrics are here without the internet. Doesn't replace anything."""
        body = check.fields(call.body)
        lyrics = check.fields(body.get("lyrics"))
        name = lyrics_name(check.video_id(body.get("videoId")))
        known = self._memory.cached(name)
        if lyrics.get("lines") and not (known and known[0]["lines"]):
            self._memory.store(name, {key: lyrics.get(key) for key in ("synced", "exact", "lines", "source")})

    def lyrics(self, call: Call) -> list[str]:
        """The songs whose lyrics are here already."""
        return self._memory.names(lyrics_name(""))

    def _file(self, body: Json) -> Path:
        file = Path(check.name(body.get("file"), "The file", limit=2000))
        if not file.is_file():
            raise ApiError("not_found", "The copied file is gone.")
        return file

    # -- playing ----------------------------------------------------------

    def paths(self, call: Call) -> dict[str, str]:
        """Where the songs are, because the app plays the files itself."""
        return {str(id): path for id, path, missing in self._services.library.files() if not missing}

    def listen(self, call: Call) -> Json:
        """The whole song from YouTube as a file that will be cleaned up later."""
        video_id = check.video_id(call.params["video_id"])
        with self._lock:
            lock = self._locks.setdefault(video_id, threading.Lock())
        with lock:  # tapping twice doesn't fetch twice
            target = self._listening / f"{video_id}.m4a"
            if target.is_file():
                target.touch()
            else:
                self._fetch(video_id, target)
                self._tidy(keep=target)
        return {"file": str(target)}

    def _fetch(self, video_id: str, target: Path) -> None:
        name = uuid.uuid4().hex
        pieces, joined = self._listening / f"{name}.part", self._listening / f"{name}.tmp"
        try:
            with pieces.open("wb") as out:
                at, total, failures = 0, 1, 0
                while at < total:
                    try:
                        piece = self._streams.read(video_id, at, at + PIECE - 1)
                    except OnlineError as error:
                        failures += 1
                        if failures > _RETRIES or not (error.temporary or (at and error.code == "offline")):
                            raise
                        time.sleep(failures)  # continues where it stopped
                        continue
                    out.write(piece.data)
                    at, total = at + len(piece.data), piece.total
            mp4.join(pieces, joined)
            joined.replace(target)
        except mp4.NotReadable as error:
            raise OnlineError("youtube", "YouTube sent this song in a form SoloQ can't read. Try again later.") from error
        finally:
            pieces.unlink(missing_ok=True)
            joined.unlink(missing_ok=True)

    def _tidy(self, keep: Path) -> None:
        songs = sorted(self._listening.glob("*.m4a"), key=lambda file: file.stat().st_mtime, reverse=True)
        for file in songs[_KEPT:]:
            if file != keep:
                file.unlink(missing_ok=True)


def routes(services: Services) -> list[Route]:
    phone = Handheld(services)
    return [
        route("POST", "/api/local/plan", phone.plan),
        route("POST", "/api/local/cover", phone.take_cover),
        route("POST", "/api/local/song", phone.take_song),
        route("POST", "/api/local/playlists", phone.take_playlists),
        route("POST", "/api/local/lyrics", phone.take_lyrics),
        route("GET", "/api/local/lyrics", phone.lyrics),
        route("GET", "/api/local/paths", phone.paths),
        route("POST", "/api/local/listen/{video_id}", phone.listen),
    ]


def _objects(body: Json, name: str) -> list[Json]:
    found = body.get(name)
    if not isinstance(found, list) or not all(isinstance(item, dict) for item in found):
        raise ApiError("invalid", "This list can't be read.")
    return found


def _suffix(file: Path) -> str:
    with file.open("rb") as opened:
        return ".m4a" if opened.read(8)[4:] == b"ftyp" else ".mp3"
