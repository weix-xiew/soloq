"""The download queue.

One lock guards the queue in memory and its rows in the database. Events are published while it is held,
so the UI sees changes in the order they happened. Network, disk and FFmpeg work never holds it.

Each time a job is worked on it gets a `_Run`. Pausing or cancelling only marks that run as stopped; the worker
notices, leaves, and the job can be started again after that. This is why a job never runs in two threads.
"""

from __future__ import annotations

import errno
import json
import logging
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mutagen import File as read_audio

from ..core import text
from ..core.events import EventHub
from ..core.paths import Paths
from ..data.db import Database, chunks, marks
from ..data.library import DUPLICATE_TOLERANCE_SECONDS, Library
from ..data.playlists import Playlists
from ..data.settings import Settings
from . import ffmpeg, files, mp4, shapes, tags, ytdlp
from .covers import LARGE, Covers
from .errors import OnlineError, Stopped
from .ytmusic import YouTubeMusic

Json = dict[str, Any]

ACTIVE = ("resolving", "downloading", "converting")
FINISHED = ("done", "duplicate")

_EVENT_SECONDS = 0.2
_STOP_SECONDS = 2.0
_KEPT_FINISHED = 200  # rows remembered across restarts
_STRIKES = 3  # this many jobs in a row failing for the same outside reason pauses the queue
# How much of the progress bar each step gets.
_DOWNLOADED, _CONVERTED = 0.85, 0.98

log = logging.getLogger("soloq.downloads")


@dataclass(eq=False, slots=True)
class _Run:
    """One attempt at a job, in one thread."""

    stop: threading.Event = field(default_factory=threading.Event)
    committing: bool = False  # the song is being added to the library: too late to pause or cancel
    thread: threading.Thread | None = None

    def check(self) -> None:
        if self.stop.is_set():
            raise Stopped


@dataclass(eq=False, slots=True)
class _Job:
    id: int
    meta: Json  # an OnlineTrack, plus "resolved" and "alsoIn"
    created: int
    status: str = "queued"
    error: str | None = None
    force: bool = False
    playlist_id: int | None = None
    playlist_pos: int | None = None
    track_id: int | None = None
    progress: float = 0.0
    speed: float | None = None
    eta: float | None = None
    run: _Run | None = None
    published: float = 0.0

    @property
    def video_id(self) -> str:
        return self.meta["videoId"]

    def placements(self) -> list[tuple[int, int]]:
        """Every playlist waiting for this song, with its position there."""
        first = [] if self.playlist_id is None else [(self.playlist_id, self.playlist_pos or 0)]
        return first + [(playlist, pos) for playlist, pos in self.meta.get("alsoIn", ())]

    def public(self) -> Json:
        meta = self.meta
        return {
            "id": self.id,
            "videoId": meta["videoId"],
            "title": meta["title"],
            "artist": ", ".join(a["name"] for a in meta["artists"]),
            "album": meta["album"]["name"] if meta["album"] else None,
            "thumb": meta["thumb"],
            "duration": meta["duration"],
            "status": self.status,
            "progress": round(self.progress, 4),
            "speed": self.speed,
            "eta": self.eta,
            "error": self.error,
            "trackId": self.track_id,
            "created": self.created,
        }


class Downloader:
    retry_waits: Sequence[float] = (2.0, 6.0)

    def __init__(
        self,
        db: Database,
        library: Library,
        playlists: Playlists,
        settings: Settings,
        yt: YouTubeMusic,
        covers: Covers,
        events: EventHub,
        paths: Paths,
        *,
        convert: bool = True,
    ) -> None:
        """Without `convert` songs stay as YouTube sends them (AAC in .m4a), which needs no FFmpeg."""
        self._db = db
        self._library = library
        self._playlists = playlists
        self._settings = settings
        self._yt = yt
        self._covers = covers
        self._events = events
        self._paths = paths
        self._convert = convert
        self._lock = threading.RLock()
        self._commit_lock = threading.Lock()
        self._running = False
        self._runs: set[_Run] = set()
        self._strikes = 0
        self._jobs: dict[int, _Job] = {}  # in queue order
        self._load()
        # Ids are never reused while the app runs: a cancelled worker may still be leaving its folder.
        self._next_id = max(self._jobs, default=0) + 1
        self._told_paused = self._is_paused()

    def _load(self) -> None:
        with self._db.transaction():
            self._db.run(
                "DELETE FROM downloads WHERE status IN ('done', 'duplicate') AND id NOT IN"
                " (SELECT id FROM downloads WHERE status IN ('done', 'duplicate') ORDER BY id DESC LIMIT ?)",
                (_KEPT_FINISHED,),
            )
            self._db.run(f"UPDATE downloads SET status = 'queued' WHERE status IN ({marks(ACTIVE)})", ACTIVE)
        for row in self._db.all("SELECT * FROM downloads ORDER BY id"):
            self._jobs[row["id"]] = _Job(
                id=row["id"],
                meta=_online_track(json.loads(row["meta"])),
                created=row["created_at"],
                status=row["status"],
                error=row["error"],
                force=bool(row["force"]),
                playlist_id=row["playlist_id"],
                playlist_pos=row["playlist_pos"],
                track_id=row["track_id"],
                progress=1.0 if row["status"] == "done" else 0.0,
            )

    # -- lifecycle -------------------------------------------------------

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            needed = {str(job.id) for job in self._jobs.values() if job.status not in FINISHED}
        for leftover in self._paths.temp.iterdir():
            if leftover.name not in needed:
                files.delete_tree(leftover, patience=0) if leftover.is_dir() else files.delete(leftover)
        with self._lock:
            self._running = True
            self._pump()

    def stop(self) -> None:
        """Leave quickly; what was running continues after the next start."""
        with self._lock:
            self._running = False
            for job in self._jobs.values():
                if job.run:
                    job.run.stop.set()
                    if job.status in ACTIVE and not job.run.committing:
                        self._set(job, "queued")
            threads = [run.thread for run in self._runs if run.thread]
        deadline = time.monotonic() + _STOP_SECONDS
        for thread in threads:
            if thread is not threading.current_thread():
                thread.join(max(0.0, deadline - time.monotonic()))

    def wake(self) -> None:
        with self._lock:
            self._pump()

    def hold_commits(self) -> AbstractContextManager[Any]:
        """While held, no finished song enters the library. Used when the music folder changes."""
        return self._commit_lock

    # -- the queue -------------------------------------------------------

    def snapshot(self) -> Json:
        with self._lock:
            return {"paused": self._is_paused(), "jobs": [job.public() for job in self._jobs.values()]}

    def enqueue(self, tracks: Iterable[Json], playlist_id: int | None = None, force: bool = False) -> Json:
        """Queue songs. With a playlist, every song gets the position it has in `tracks`."""
        wanted = [_online_track(track) for track in tracks]
        keys = [_song_key(track) for track in wanted]
        added: list[_Job] = []
        replaced: list[_Job] = []
        duplicates: list[Json] = []
        placed = False
        now = int(time.time())
        with self._lock:
            waiting: dict[str, _Job] = {}
            ended: dict[str, list[_Job]] = defaultdict(list)
            alike: dict[str, list[_Job]] = defaultdict(list)
            for job in self._jobs.values():
                if job.status in FINISHED or job.status == "failed":
                    ended[job.video_id].append(job)
                else:
                    waiting[job.video_id] = job
                    alike[_song_key(job.meta)].append(job)
            next_id = self._next_id
            with self._db.transaction():
                start = self._playlists.next_pos(playlist_id) if playlist_id is not None else 0
                for offset, (meta, song_key) in enumerate(zip(wanted, keys, strict=True)):
                    video_id = meta["videoId"]
                    if not video_id:
                        continue
                    pos = start + offset
                    found = self._library_duplicate(meta, force)
                    if found:
                        track_id, reason = found
                        duplicates.append({"videoId": video_id, "trackId": track_id, "reason": reason})
                        if playlist_id is not None:
                            self._playlists.place(playlist_id, track_id, pos)
                            placed = True
                        continue
                    twin, reason = waiting.get(video_id), "same"
                    if twin is None and not force:
                        twin, reason = _alike(alike.get(song_key, ()), meta["duration"]), "similar"
                    if twin:
                        duplicates.append({"videoId": video_id, "trackId": None, "reason": reason})
                        if playlist_id is not None:
                            self._also_in(twin, playlist_id, pos)
                        continue
                    job = _Job(
                        id=next_id, meta=meta, created=now, force=force,
                        playlist_id=playlist_id, playlist_pos=pos if playlist_id is not None else None,
                    )  # fmt: skip
                    next_id += 1
                    added.append(job)
                    for old in ended.pop(video_id, []):
                        replaced.append(old)
                        if old.status == "failed":  # playlists still waiting for it now wait for the new job
                            for playlist, old_pos in old.placements():
                                self._also_in(job, playlist, old_pos)
                    waiting[video_id] = job
                    alike[song_key].append(job)
                self._delete_rows(replaced)
                self._db.many(
                    "INSERT INTO downloads(id, video_id, meta, status, force, playlist_id, playlist_pos, created_at)"
                    " VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                    [(j.id, j.video_id, _dump(j.meta), j.status, int(j.force), j.playlist_id, j.playlist_pos, now) for j in added],
                )
            self._next_id = next_id
            for job in replaced:
                self._jobs.pop(job.id, None)
            self._jobs.update((job.id, job) for job in added)
            if added:
                self._publish_all()
                self._pump()
        if placed:
            self._publish_playlists([playlist_id])
        self._clean_up(replaced)
        return {"queued": len(added), "duplicates": duplicates}

    def pause(self, id: int) -> None:
        with self._lock:
            job = self._jobs.get(id)
            if job and self._interrupt(job):
                self._set(job, "paused")

    def resume(self, id: int) -> None:
        self._requeue(id, "paused")

    def retry(self, id: int) -> None:
        self._requeue(id, "failed")

    def force(self, id: int) -> None:
        """Download a song even though a similar one is in the library."""
        self._requeue(id, "duplicate", force=True)

    def cancel(self, id: int) -> None:
        with self._lock:
            job = self._jobs.get(id)
            if job is None or (job.run and job.run.committing and job.status not in FINISHED):
                return
            if job.run:
                job.run.stop.set()
            del self._jobs[id]
            self._delete_rows([job])
            self._publish_all()
        self._clean_up([job])

    def pause_all(self) -> None:
        with self._lock:
            paused = [job for job in self._jobs.values() if self._interrupt(job)]
            self._set_many(paused, "paused")

    def resume_all(self) -> None:
        with self._lock:
            self._strikes = 0
            self._set_many([job for job in self._jobs.values() if job.status == "paused"], "queued")
            self._pump()

    def clear_finished(self) -> None:
        self._drop([job for job in list(self._jobs.values()) if job.status in FINISHED])

    def forget_tracks(self, track_ids: Iterable[int]) -> None:
        """Drop finished entries of songs that were deleted from the library."""
        gone = set(track_ids)
        self._drop([job for job in list(self._jobs.values()) if job.status in FINISHED and job.track_id in gone])

    def _drop(self, jobs: list[_Job]) -> None:
        with self._lock:
            jobs = [job for job in jobs if self._jobs.get(job.id) is job and job.status in FINISHED]
            if not jobs:
                return
            for job in jobs:
                del self._jobs[job.id]
            with self._db.transaction():
                self._delete_rows(jobs)
            self._publish_all()
        self._clean_up(jobs)

    def _requeue(self, id: int, expected: str, force: bool = False) -> None:
        with self._lock:
            job = self._jobs.get(id)
            if job is None or job.status != expected:
                return
            job.force = job.force or force
            job.track_id = None
            self._strikes = 0
            self._set(job, "queued")
            self._pump()

    # -- state, always under the lock ------------------------------------

    def _is_paused(self) -> bool:
        """The queue counts as paused when only paused jobs are left to do."""
        states = {job.status for job in self._jobs.values()}
        return "paused" in states and "queued" not in states and states.isdisjoint(ACTIVE)

    def _interrupt(self, job: _Job) -> bool:
        """Stop a waiting or working job. False when there is nothing left to stop."""
        if job.status != "queued" and job.status not in ACTIVE:
            return False
        if job.run:
            if job.run.committing:
                return False
            job.run.stop.set()
        return True

    def _set(self, job: _Job, status: str, error: str | None = None) -> None:
        """Change a job's status, in memory, in the database and in the UI."""
        job.status, job.error = status, error
        job.speed = job.eta = None
        if status == "done":
            job.progress = 1.0
        self._db.run(
            "UPDATE downloads SET status = ?, error = ?, track_id = ?, force = ?, meta = ? WHERE id = ?",
            (status, error, job.track_id, int(job.force), _dump(job.meta), job.id),
        )
        if self._is_paused() != self._told_paused:
            self._publish_all()
        else:
            self._publish(job)

    def _set_many(self, jobs: list[_Job], status: str, error: str | None = None) -> None:
        if not jobs:
            return
        for job in jobs:
            job.status, job.error = status, error
            job.speed = job.eta = None
        with self._db.transaction():
            for part in chunks(jobs):
                self._db.run(
                    f"UPDATE downloads SET status = ?, error = ? WHERE id IN ({marks(part)})",
                    (status, error, *(job.id for job in part)),
                )
        self._publish_all()

    def _also_in(self, job: _Job, playlist_id: int, pos: int) -> None:
        """A queued song was imported with another playlist too."""
        if playlist_id in (playlist for playlist, _ in job.placements()):
            return
        job.meta = {**job.meta, "alsoIn": [*job.meta.get("alsoIn", ()), [playlist_id, pos]]}
        self._db.run("UPDATE downloads SET meta = ? WHERE id = ?", (_dump(job.meta), job.id))

    def _delete_rows(self, jobs: Sequence[_Job]) -> None:
        for part in chunks(jobs):
            self._db.run(f"DELETE FROM downloads WHERE id IN ({marks(part)})", [job.id for job in part])

    def _publish(self, job: _Job) -> None:
        job.published = time.monotonic()
        self._events.publish("download", job.public())

    def _publish_all(self) -> None:
        self._told_paused = self._is_paused()
        self._events.publish("downloads", self.snapshot())

    def _publish_playlists(self, ids: Iterable[int]) -> None:
        for id in dict.fromkeys(ids):
            playlist = self._playlists.get(id)
            if playlist:
                self._events.publish("playlist", playlist)

    def _pump(self) -> None:
        """Start the next queued jobs, up to the allowed number."""
        if not self._running or not self._can_work():  # the interface offers to fetch FFmpeg; `wake` follows
            return
        free = self._settings["parallel_downloads"] - len(self._runs)
        for job in list(self._jobs.values()):
            if free <= 0:
                return
            if job.status == "queued" and job.run is None:
                free -= 1
                run = job.run = _Run()
                run.thread = threading.Thread(target=self._work, args=(job, run), name=f"download-{job.id}", daemon=True)
                self._runs.add(run)
                self._set(job, "resolving")
                run.thread.start()

    def _can_work(self) -> bool:
        return not self._convert or ffmpeg.find() is not None

    # -- working on one job ----------------------------------------------

    def _work(self, job: _Job, run: _Run) -> None:
        try:
            self._try(job, run)
        except Stopped:
            pass
        except OnlineError as error:
            self._fail(job, run, error.message, outside=error.temporary or error.limited)
        except Exception as error:
            log.exception("Download of %s failed", job.video_id)
            self._fail(job, run, _explain(error))
        finally:
            with self._lock:
                job.run = None
                self._runs.discard(run)
                gone = job.id not in self._jobs
                self._pump()
            if gone or job.status in FINISHED:
                files.delete_tree(self._folder(job))

    def _try(self, job: _Job, run: _Run) -> None:
        for wait in (*self.retry_waits, None):
            try:
                self._process(job, run)
                return
            except OnlineError as error:
                if not error.temporary or wait is None:
                    raise
                if run.stop.wait(wait):
                    raise Stopped from None

    def _process(self, job: _Job, run: _Run) -> None:
        if not self._can_work():
            raise OnlineError("invalid", "FFmpeg is missing, so songs can't be converted to MP3. Get it in Settings and try again.")
        self._advance(job, run, "resolving")
        meta = self._resolve(job.meta)
        with self._lock:
            run.check()
            job.meta = {**meta, "resolved": True, **({"alsoIn": job.meta["alsoIn"]} if "alsoIn" in job.meta else {})}
        if self._already_here(job, run):
            return

        folder = self._folder(job)
        folder.mkdir(parents=True, exist_ok=True)
        fetched = self._fetched(job, run, folder)

        self._advance(job, run, "converting")
        if self._convert:
            quality = self._settings["mp3_quality"]
            song = folder / "song.mp3"
            ffmpeg.to_mp3(
                fetched.path, song, quality, fetched.duration or meta["duration"],
                lambda part: self._report(job, run, _DOWNLOADED + part * (_CONVERTED - _DOWNLOADED)),
                run.stop.is_set,
            )  # fmt: skip
        else:
            quality, song = "m4a", folder / "song.m4a"
            mp4.join(fetched.path, song)
        cover, color = self._cover(meta)
        picture = self._covers.path(cover) if cover else None
        tags.write(
            song,
            title=meta["title"],
            artists=[a["name"] for a in meta["artists"]],
            album=meta["album"]["name"] if meta["album"] else None,
            track_no=meta["trackNo"],
            year=meta["year"],
            video_id=meta["videoId"],
            cover=picture.read_bytes() if picture else None,
        )
        meta = {**meta, "duration": round(read_audio(song).info.length, 3)}
        track_id = self._commit(job, run, meta, song, quality=quality, cover=cover, color=color)
        if track_id is not None:
            try:
                self._add_artist_images(run, track_id)
            except Stopped:
                raise
            except Exception:  # the song itself is safely in the library
                log.exception("No artist picture for track %s", track_id)

    def _folder(self, job: _Job) -> Path:
        return self._paths.temp / str(job.id)

    def _advance(self, job: _Job, run: _Run, status: str) -> None:
        with self._lock:
            run.check()
            if job.status != status:
                self._set(job, status)

    def _report(self, job: _Job, run: _Run, progress: float, speed: float | None = None, eta: float | None = None) -> None:
        with self._lock:
            run.check()
            job.progress, job.speed, job.eta = max(job.progress, progress), speed, eta
            if time.monotonic() - job.published >= _EVENT_SECONDS:
                self._publish(job)

    def _fail(self, job: _Job, run: _Run, message: str, outside: bool = False) -> None:
        with self._lock:
            if run.stop.is_set() or not self._running:
                return  # interrupted work may end in any error
            job.progress = 0.0
            self._set(job, "failed", message)
            # Offline or limited by YouTube: the rest of a long queue would only fail the same way.
            self._strikes = self._strikes + 1 if outside else 0
            if self._strikes >= _STRIKES:
                self._strikes = 0
                self._set_many([j for j in self._jobs.values() if j.status == "queued"], "paused", message)

    # -- steps -----------------------------------------------------------

    def _resolve(self, meta: Json) -> Json:
        """Complete the metadata. What came with the request is kept unless it was only a guess."""
        kept = self._from_library(meta["videoId"])
        if kept:
            return {**meta, **kept}
        if meta.get("resolved"):
            return meta
        if not (meta["title"] and meta["artists"] and meta["album"] and meta["thumb"]):
            try:
                fresh = self._yt.track(meta["videoId"])
            except OnlineError as error:
                if error.temporary or not meta["title"]:
                    raise
            else:
                known = {name: value for name, value in fresh.items() if value and name in meta}
                meta = {**meta, **known, "trackNo": meta["trackNo"] or fresh.get("trackNo")}
        album = meta["album"]
        if album and album.get("id") and not (meta["trackNo"] and meta["year"] and meta["thumb"]):
            try:
                page = self._yt.album(album["id"])
            except OnlineError as error:
                if error.temporary:
                    raise
            else:
                key = _song_key(meta)
                entry = next((t for t in page["tracks"] if t["videoId"] == meta["videoId"] or _song_key(t) == key), {})
                meta = {
                    **meta,
                    "trackNo": meta["trackNo"] or entry.get("trackNo"),
                    "year": meta["year"] or page["year"],
                    "thumb": meta["thumb"] or page["thumb"],
                }
        return {**meta, "artists": meta["artists"] or [{"name": "Unknown artist", "id": None}]}

    def _from_library(self, video_id: str) -> Json | None:
        """A song whose file went missing keeps the names it has in the library, edits included."""
        row = self._db.one("SELECT id, cover, color FROM tracks WHERE video_id = ?", (video_id,))
        if row is None:
            return None
        bundle = self._library.bundle([row["id"]])
        track = bundle["tracks"][0]
        artists = {a["id"]: {"name": a["name"], "id": a["ytId"]} for a in bundle["artists"]}
        album = bundle["albums"][0] if bundle["albums"] else None
        return {
            "title": track["title"],
            "artists": [artists[id] for id in track["artistIds"]] or [{"name": track["artist"], "id": None}],
            "album": {"name": album["title"], "id": album["ytId"]} if album else None,
            "year": album["year"] if album else None,
            "trackNo": track["trackNo"],
            "cover": [row["cover"], row["color"]],
        }

    def _library_duplicate(self, meta: Json, force: bool) -> tuple[int, str] | None:
        artist = meta["artists"][0]["name"] if meta["artists"] else ""
        found = self._library.find_duplicate(meta["videoId"], meta["title"], artist, meta["duration"])
        return None if found and force and found[1] == "similar" else found

    def _already_here(self, job: _Job, run: _Run, meta: Json | None = None) -> bool:
        found = self._library_duplicate(meta or job.meta, job.force)
        if not found:
            return False
        with self._lock:
            run.check()
            job.track_id = found[0]
            placements = job.placements()
            for playlist_id, pos in placements:
                self._place(playlist_id, found[0], pos)
            self._set(job, "duplicate")
        self._publish_playlists(playlist for playlist, _ in placements)
        return True

    def _place(self, playlist_id: int, track_id: int, pos: int) -> None:
        with self._db.transaction():
            if self._db.one("SELECT 1 FROM playlists WHERE id = ?", (playlist_id,)):  # may have been deleted meanwhile
                self._playlists.place(playlist_id, track_id, pos)

    def _fetched(self, job: _Job, run: _Run, folder: Path) -> ytdlp.Fetched:
        """The original audio; kept from last time when the job was interrupted while converting."""
        note = folder / "fetched.json"
        if note.is_file():
            saved = json.loads(note.read_text("utf-8"))
            if (folder / saved["name"]).is_file():
                return ytdlp.Fetched(folder / saved["name"], saved["duration"])

        def report(part: float | None, speed: float | None, eta: float | None) -> None:
            self._advance(job, run, "downloading")  # until the first bytes arrive the song is still being looked up
            self._report(job, run, job.progress if part is None else part * _DOWNLOADED, speed, eta)

        fetched = self._fetch(job.video_id, folder, report, run.stop.is_set)
        run.check()
        note.write_text(json.dumps({"name": fetched.path.name, "duration": fetched.duration}), "utf-8")
        return fetched

    def _fetch(
        self, video_id: str, folder: Path, on_progress: ytdlp.Progress, should_stop: Callable[[], bool]
    ) -> ytdlp.Fetched:
        """The only step that talks to yt-dlp; tests replace it."""
        return ytdlp.fetch_audio(video_id, folder, self._paths.cache, on_progress, should_stop, m4a=not self._convert)

    def _cover(self, meta: Json) -> tuple[str | None, str | None]:
        saved, color = meta.get("cover") or (None, None)
        if saved and self._covers.path(saved):
            return saved, color
        thumb = meta["thumb"]
        video = f"https://i.ytimg.com/vi/{meta['videoId']}"
        candidates = [f"{video}/maxresdefault.jpg", f"{video}/hqdefault.jpg"]
        if shapes.is_google_image(thumb):
            candidates.insert(0, shapes.sized(thumb, LARGE))
        elif thumb:
            candidates.append(thumb)
        return self._covers.download(candidates) or (None, None)

    def _commit(
        self, job: _Job, run: _Run, meta: Json, song: Path, *, quality: str, cover: str | None, color: str | None
    ) -> int | None:
        """Move the file into place and add it to the library. From here on the job can't be interrupted."""
        with self._commit_lock:
            # A similar song may have finished while this one was downloading.
            if self._already_here(job, run, meta):
                return None
            with self._lock:
                run.check()
                run.committing = True
            folder = Path(self._settings["music_dir"]) / text.file_name(meta["artists"][0]["name"], "Unknown artist")
            path = files.place(song, folder, text.file_name(meta["title"], "Unknown title"), song.suffix)
            try:
                with self._db.transaction():
                    track_id = self._library.add(
                        meta, path=path, size=path.stat().st_size, quality=quality, cover=cover, color=color
                    )
                    self._db.run("UPDATE downloads SET status = 'done', track_id = ? WHERE id = ?", (track_id, job.id))
            except BaseException:
                files.delete(path)
                raise
        with self._lock:
            self._strikes = 0
            job.track_id = track_id
            job.meta = {**job.meta, "duration": meta["duration"]}
            placements = job.placements()
            for playlist_id, pos in placements:
                self._place(playlist_id, track_id, pos)
            self._events.publish("library", self._library.bundle([track_id]))
            self._set(job, "done")
        self._publish_playlists(playlist for playlist, _ in placements)
        return track_id

    def _add_artist_images(self, run: _Run, track_id: int) -> None:
        """Nice to have: failures are ignored and the next song by the artist tries again."""
        for artist in self._library.artists_without_image(track_id):
            try:
                url = self._yt.artist_image(artist["ytId"])
                image = self._covers.download([url]) if url else None
            except OnlineError:
                continue
            if image:
                with self._lock:
                    run.check()
                    updated = self._library.set_artist_image(artist["id"], image[0])
                if updated:
                    self._events.publish("library", {"tracks": [], "albums": [], "artists": [updated]})

    def _clean_up(self, jobs: Iterable[_Job]) -> None:
        """Delete temp files, unless a worker is still leaving: then it does that itself."""
        for job in jobs:
            if job.run is None:
                files.delete_tree(self._folder(job), patience=0.5)


def _online_track(raw: Json) -> Json:
    """Every field of an OnlineTrack, whatever was sent."""
    video_id = raw.get("videoId")
    album = raw.get("album")
    return {
        "videoId": video_id if isinstance(video_id, str) and shapes.VIDEO_ID.fullmatch(video_id) else None,
        "title": raw.get("title") or "",
        "artists": shapes.people(raw.get("artists")),
        "album": {"name": album["name"], "id": album.get("id")} if album and album.get("name") else None,
        "duration": raw.get("duration"),
        "thumb": raw.get("thumb"),
        "explicit": bool(raw.get("explicit")),
        "year": raw.get("year"),
        "trackNo": raw.get("trackNo"),
        **{name: raw[name] for name in ("resolved", "alsoIn") if name in raw},
    }


def _song_key(meta: Json) -> str:
    return text.song_key(meta["title"], meta["artists"][0]["name"] if meta["artists"] else "")


def _alike(jobs: Iterable[_Job], duration: float | None) -> _Job | None:
    for job in jobs:
        other = job.meta["duration"]
        if duration and other and abs(other - duration) <= DUPLICATE_TOLERANCE_SECONDS:
            return job
    return None


def _dump(meta: Json) -> str:
    return json.dumps(meta, ensure_ascii=False)


def _explain(error: Exception) -> str:
    if isinstance(error, OSError):
        if error.errno == errno.ENOSPC:
            return "There isn't enough space on the disk. Free some up and try again."
        if isinstance(error, PermissionError):
            return "SoloQ isn't allowed to write to the music folder. Check the folder in Settings."
        return "The song couldn't be saved. Check that the music folder is available and try again."
    if isinstance(error, ffmpeg.FFmpegError):
        return "FFmpeg couldn't convert this song. Try again, or update FFmpeg."
    return "Something unexpected went wrong. Try again."
