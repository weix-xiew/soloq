"""Fakes and fixtures shared by the API tests; there are no tests in here."""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image
from starlette.testclient import TestClient

from soloq.api.app import create_app
from soloq.api.errors import ApiError
from soloq.api.security import Session
from soloq.api.shell import Look, PlayerStatus
from soloq.core.events import EventHub
from soloq.data.db import Database
from soloq.data.history import History
from soloq.data.library import Library
from soloq.data.playlists import Playlists
from soloq.data.settings import Settings
from soloq.services.covers import Covers
from soloq.services.streams import Piece

PORT = 8700
UPDATE = {"state": "idle", "current": "1.0.0", "latest": None, "progress": 0.0, "error": None, "installFailed": False, "blocked": None}
TOOLS = {"ffmpeg": False, "busy": False, "progress": 0.0, "error": None}


class Events(EventHub):
    def __init__(self) -> None:
        super().__init__()
        self.sent: list[tuple[str, Any]] = []

    def publish(self, kind: str, data: Any = None) -> None:
        self.sent.append((kind, data))
        super().publish(kind, data)

    def last(self, kind: str) -> Any:
        return next(data for sent, data in reversed(self.sent) if sent == kind)


class Recorder:
    """Accepts the listed calls and remembers them; `answers` holds return values or exceptions."""

    def __init__(self, **answers: Any) -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.answers = answers

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_") or name not in self.answers:
            raise AttributeError(name)

        def call(*args: Any, **kwargs: Any) -> Any:
            self.calls.append((name, *args, kwargs) if kwargs else (name, *args))
            answer = self.answers[name]
            if isinstance(answer, Exception):
                raise answer
            return answer

        return call


class FakeShell:
    desktop = True

    def __init__(self) -> None:
        self.calls: list[Any] = []
        self.folder: str | None = None
        self.status = PlayerStatus()

    def show(self) -> None:
        self.calls.append("show")

    def fullscreen(self, on: bool) -> None:
        self.calls.append(("fullscreen", on))

    def look(self, look: Look) -> None:
        self.calls.append(look)

    def pick_folder(self, start: Path) -> str | None:
        self.calls.append(("pick", start))
        return self.folder

    def reveal(self, file: Path) -> None:
        self.calls.append(("reveal", file))

    def player_changed(self, status: PlayerStatus) -> None:
        self.status = status


def online_track(video_id: str = "aaaaaaaaaaa", title: str = "Song", **more: Any) -> dict[str, Any]:
    return {
        "videoId": video_id, "title": title, "artists": [{"name": "Artist", "id": "UC1"}], "album": None, "duration": 200,
        "thumb": None, "available": True, "explicit": False, "year": None, "trackNo": None, **more,
    }  # fmt: skip


def picture(size: tuple[int, int] = (300, 200), kind: str = "PNG") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "#c04020").save(buffer, kind)
    return buffer.getvalue()


@pytest.fixture
def services(tmp_path: Path) -> Iterator[SimpleNamespace]:
    db = Database(tmp_path / "library.db")
    settings = Settings(db)
    settings.update({"music_dir": str(tmp_path / "music"), "rights_ack": True})
    names = ("pause", "resume", "cancel", "retry", "force", "pause_all", "resume_all", "clear_finished", "wake")
    engine = {"current": "2026.12.12", "latest": None, "restartNeeded": False}
    yield SimpleNamespace(
        db=db,
        settings=settings,
        library=Library(db),
        playlists=Playlists(db),
        history=History(db),
        events=Events(),
        covers=Covers(tmp_path / "covers"),
        yt=Recorder(
            search={"songs": [], "artists": [], "albums": [], "playlists": []},
            suggest=["one"], artist={"id": "UC1"}, album={"id": "MPRE1"}, playlist={"id": "PL1"},
        ),  # fmt: skip
        downloader=Recorder(
            enqueue={"queued": 1, "duplicates": []}, snapshot={"paused": False, "jobs": []}, **dict.fromkeys(names)
        ),
        recommendations=Recorder(
            get={"tracks": [], "basedOn": [], "updated": None}, for_playlist={"tracks": [], "basedOn": ["Artist"]}
        ),
        maintenance=Recorder(delete_tracks=None, move_library=None),
        streams=Recorder(prepare=None, read=Piece(b"sound", 5, 500, "audio/webm")),
        app_update=Recorder(status=UPDATE, check=UPDATE, download=UPDATE, install=None),
        tools=Recorder(status=TOOLS, install={**TOOLS, "busy": True}),
        updater=Recorder(status=engine, check=engine, update={**engine, "restartNeeded": True}),
    )
    db.close()


@pytest.fixture
def shell() -> FakeShell:
    return FakeShell()


@pytest.fixture
def session() -> Session:
    return Session(PORT, "right-token")


@pytest.fixture
def stranger(services: SimpleNamespace, session: Session, shell: FakeShell, tmp_path: Path) -> Iterator[TestClient]:
    """A client that has not opened the sign-in address."""
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<title>SoloQ</title>", "utf-8")
    (static / "assets" / "index-abc123.js").write_text("export {}", "utf-8")
    app = create_app(services, session, shell, static)
    with TestClient(app, base_url=session.origin, follow_redirects=False) as client:
        yield client


@pytest.fixture
def client(stranger: TestClient, session: Session) -> TestClient:
    stranger.cookies.set(session.cookie, session.token)
    return stranger


@pytest.fixture
def add_track(services: SimpleNamespace, tmp_path: Path):
    """Add a track to the library, with a small file unless told otherwise."""

    def add(video_id: str = "aaaaaaaaaaa", title: str = "Song", *, data: bytes | None = b"\xff\xfb" + bytes(998)) -> int:
        path = tmp_path / "music" / f"{video_id}.mp3"
        if data is not None:
            path.write_bytes(data)
        meta = online_track(video_id, title, album={"name": "Album", "id": "MPRE1"}, year="2020", trackNo=3)
        return services.library.add(meta, path=path, size=1000, quality="320", cover=None, color=None)

    return add


def refused(response: Any, code: str, status: int) -> None:
    """The contract's error shape."""
    assert response.status_code == status, response.text
    body = response.json()
    assert body["error"] == code
    assert body["message"] and set(body) == {"error", "message"}


__all__ = ["ApiError", "FakeShell", "add_track", "client", "online_track", "picture", "refused", "services", "session", "shell", "stranger"]
