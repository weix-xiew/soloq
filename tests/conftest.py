"""Shared fixtures: a real database, library and FFmpeg; only the network is replaced."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from soloq.core.paths import Paths
from soloq.data.db import Database
from soloq.data.history import History
from soloq.data.library import Library
from soloq.data.playlists import Playlists
from soloq.data.settings import Settings
from soloq.services import ffmpeg
from soloq.services.covers import Covers
from soloq.services.downloader import Downloader
from soloq.services.errors import OnlineError, Stopped
from soloq.services.ytdlp import Fetched


class RecordedEvents:
    """Stands in for EventHub and remembers everything, encoded the way the real one does."""

    def __init__(self) -> None:
        self.log: list[tuple[str, Any]] = []

    def publish(self, kind: str, data: Any = None) -> None:
        self.log.append((kind, json.loads(json.dumps(data, ensure_ascii=False))))

    def of(self, kind: str) -> list[Any]:
        return [data for name, data in list(self.log) if name == kind]


class FakeYouTubeMusic:
    def __init__(self) -> None:
        self.tracks: dict[str, dict] = {}
        self.albums: dict[str, dict] = {}
        self.radios: dict[str, list[dict]] = {}
        self.calls: list[tuple[str, str]] = []

    def _get(self, kind: str, source: dict, id: str) -> Any:
        self.calls.append((kind, id))
        if id not in source:
            raise OnlineError("not_found", "It isn't there.")
        if isinstance(source[id], Exception):
            raise source[id]
        return source[id]

    def track(self, id: str) -> dict:
        return self._get("track", self.tracks, id)

    def album(self, id: str) -> dict:
        return self._get("album", self.albums, id)

    def radio(self, id: str, limit: int = 25) -> list[dict]:
        return self._get("radio", self.radios, id)[:limit]

    def artist_image(self, id: str) -> str | None:
        self.calls.append(("artist_image", id))
        return f"https://yt3.googleusercontent.com/{id}=w544-h544"


class OfflineCovers(Covers):
    """Every address answers with a picture whose colour depends on the address."""

    def _get(self, url: str) -> bytes:
        return picture((sum(url.encode()) % 200, 40, 200))


class FakeDownloader(Downloader):
    """Replaces the yt-dlp step by copying a generated tone, slowly enough to be interrupted when asked."""

    retry_waits = (0.02, 0.02)

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.tone: Path | None = None
        self.gates: dict[str, threading.Event] = {}  # the download of a video waits for its gate
        self.deaf: set[str] = set()  # these don't notice a stop request until the gate opens
        self.failures: dict[str, list[Exception]] = {}
        self.fetches: list[str] = []
        self.busy: set[int] = set()
        self.most_busy = 0
        self.overlaps = 0
        self._guard = threading.Lock()

    def _process(self, job, run) -> None:
        with self._guard:
            self.overlaps += job.id in self.busy
            self.busy.add(job.id)
            self.most_busy = max(self.most_busy, len(self.busy))
        try:
            super()._process(job, run)
        finally:
            with self._guard:
                self.busy.discard(job.id)

    def _fetch(self, video_id, folder, on_progress, should_stop) -> Fetched:
        self.fetches.append(video_id)
        if self.failures.get(video_id):
            raise self.failures[video_id].pop(0)
        on_progress(0.5, 1000.0, 1.0)
        gate = self.gates.get(video_id)
        while gate and not gate.wait(0.01):
            if should_stop() and video_id not in self.deaf:
                raise Stopped
        on_progress(1.0, 1000.0, 0.0)
        target = folder / "source.251.webm"
        target.write_bytes(self.tone.read_bytes())
        return Fetched(target, 2.0)


@pytest.fixture(scope="session")
def tone(tmp_path_factory) -> Path:
    """Two seconds of a sine wave as Opus, the format YouTube delivers."""
    return make_tone(tmp_path_factory.mktemp("tone") / "tone.webm", 2)


@pytest.fixture
def app(tmp_path: Path, tone: Path):
    paths = Paths(tmp_path / "data")
    db = Database(paths.database)
    settings = Settings(db)
    settings.update({"music_dir": str(tmp_path / "music"), "mp3_quality": "128"})
    events, yt, covers = RecordedEvents(), FakeYouTubeMusic(), OfflineCovers(paths.covers)
    library, playlists, history = Library(db), Playlists(db), History(db)

    def new_downloader() -> FakeDownloader:
        downloader = FakeDownloader(db, library, playlists, settings, yt, covers, events, paths)
        downloader.tone = tone
        started.append(downloader)
        return downloader

    started: list[FakeDownloader] = []
    yield SimpleNamespace(
        paths=paths, db=db, settings=settings, events=events, yt=yt, covers=covers, library=library,
        playlists=playlists, history=history, downloader=new_downloader(), new_downloader=new_downloader,
        music=tmp_path / "music",
    )  # fmt: skip
    for downloader in started:
        for gate in downloader.gates.values():
            gate.set()
        downloader.stop()
    db.close()


def make_tone(path: Path, seconds: float, frequency: int = 440) -> Path:
    codec = {".webm": ["-c:a", "libopus"], ".m4a": ["-c:a", "aac"]}[path.suffix]
    subprocess.run(
        [str(ffmpeg.find()), "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", f"sine=frequency={frequency}:duration={seconds}:sample_rate=48000", *codec, str(path)],
        check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=60,
    )  # fmt: skip
    return path


def picture(color: tuple[int, int, int], size: tuple[int, int] = (300, 300), format: str = "PNG") -> bytes:
    data = io.BytesIO()
    Image.new("RGB", size, color).save(data, format)
    return data.getvalue()


def video(number: int) -> str:
    return f"video{number:06d}"


def online(number: int = 1, **changes: Any) -> dict[str, Any]:
    """A complete OnlineTrack, distinct for every number."""
    return {
        "videoId": video(number),
        "title": f"Song {number}",
        "artists": [{"name": f"Artist {number}", "id": f"UC{number:022d}"}],
        "album": {"name": f"Album {number}", "id": f"MPREb_{number}"},
        "duration": 2,
        "thumb": f"https://yt3.googleusercontent.com/cover{number}=w544-h544",
        "available": True,
        "explicit": False,
        "year": 2020,
        "trackNo": number,
        **changes,
    }


def wait_for(condition: Callable[[], Any], timeout: float = 10) -> Any:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if result := condition():
            return result
        time.sleep(0.01)
    raise AssertionError("Nothing happened in time")
