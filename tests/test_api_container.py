"""The API on top of the real services, without touching the network."""

from __future__ import annotations

import logging
import time

import pytest
from starlette.testclient import TestClient
from test_api_fixtures import FakeShell, online_track, picture, refused

from soloq.api.app import create_app
from soloq.api.security import Session
from soloq.container import Services
from soloq.core.paths import Paths
from soloq.services import ytdlp
from soloq.services.errors import OnlineError


@pytest.fixture
def services(tmp_path, monkeypatch):
    monkeypatch.setattr(ytdlp, "fetch_audio", _offline)
    services = Services(Paths(tmp_path / "data"))
    services.settings.update({"music_dir": str(tmp_path / "music"), "rights_ack": True})
    for name in ("track", "search", "radio", "artist_image"):
        monkeypatch.setattr(services.yt, name, _offline)
    services.start()
    yield services
    services.stop()


def _offline(*args, **kwargs):
    raise OnlineError("offline", "No connection.")


@pytest.fixture
def client(services, tmp_path):
    session = Session(8700)
    with TestClient(create_app(services, session, FakeShell(), tmp_path), base_url=session.origin) as client:
        client.cookies.set(session.cookie, session.token)
        yield client


@pytest.fixture
def track_id(services, tmp_path):
    path = tmp_path / "music" / "Artist" / "Song.mp3"
    path.parent.mkdir()
    path.write_bytes(b"\xff\xfb" + bytes(998))
    return services.library.add(online_track(), path=path, size=1000, quality="320", cover=None, color=None)


def _wait(condition, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


def test_start_page_data(client, track_id):
    data = client.get("/api/bootstrap").json()
    assert [track["id"] for track in data["library"]["tracks"]] == [track_id]
    assert data["downloads"] == {"paused": False, "jobs": []}
    engine = client.get("/api/system").json()["engine"]
    assert engine["current"] and engine["latest"] is None and engine["restartNeeded"] is False
    assert client.get("/api/recommendations").json()["tracks"] == []


def test_queue(client, services):
    assert client.post("/api/downloads/pause").status_code == 200
    body = {"tracks": [online_track(), online_track("bbbbbbbbbbb", "Other")], "playlist": {"name": "Imported", "sourceId": "PL1"}}
    result = client.post("/api/downloads", json=body).json()
    assert result["queued"] == 2 and result["duplicates"] == [] and result["playlistId"]
    again = client.post("/api/downloads", json=body).json()
    assert again["queued"] == 0 and [d["reason"] for d in again["duplicates"]] == ["same", "same"]
    first, second = client.get("/api/bootstrap").json()["downloads"]["jobs"]
    for action in ("pause", "resume", "cancel"):
        assert client.post(f"/api/downloads/{first['id']}/{action}").json() == {}
    assert client.post(f"/api/downloads/999/{action}").json() == {}
    assert [job["id"] for job in client.get("/api/bootstrap").json()["downloads"]["jobs"]] == [second["id"]]


def test_song_already_there(client, track_id):
    result = client.post("/api/downloads", json={"tracks": [online_track()], "playlist": {"name": "Mine"}}).json()
    assert result["queued"] == 0 and result["duplicates"][0]["trackId"] == track_id
    playlists = client.get("/api/bootstrap").json()["playlists"]
    assert [p["trackIds"] for p in playlists] == [[track_id]]


def test_edit_and_delete(client, services, track_id):
    path = services.library.path(track_id)
    assert client.patch(f"/api/tracks/{track_id}", json={"title": "New", "artists": ["A"], "album": "B"}).status_code == 200
    assert client.post("/api/tracks/delete", json={"ids": [track_id]}).status_code == 200
    assert client.get("/api/bootstrap").json()["library"]["tracks"] == []
    assert _wait(lambda: not path.exists())


def test_redownload(client, services, track_id):
    services.library.path(track_id).unlink()
    client.post("/api/downloads/pause")
    assert client.post(f"/api/tracks/{track_id}/redownload").status_code == 200
    assert [job["title"] for job in services.downloader.snapshot()["jobs"]] == ["Song"]


def test_move_library(client, services, track_id, tmp_path):
    target = tmp_path / "elsewhere"
    assert client.post("/api/settings/move-library", json={"path": str(target)}).json() == {}
    assert _wait(lambda: services.settings["music_dir"] == str(target))
    assert target in services.library.path(track_id).parents
    refused(client.post("/api/settings/move-library", json={"path": "music"}), "invalid", 400)


def test_pictures_and_offline_errors(client):
    playlist = client.post("/api/playlists", json={"name": "Mine"}).json()["id"]
    assert client.put(f"/api/playlists/{playlist}/cover", content=picture()).status_code == 200
    refused(client.get("/api/yt/search?q=x"), "offline", 503)
    refused(client.get("/api/yt/resolve?url=https://example.com"), "invalid", 400)


def test_unexpected_errors_reach_the_log_file(client, services, monkeypatch):
    def broken(*args):
        raise RuntimeError("the reason")

    monkeypatch.setattr(services.library, "totals", broken)
    refused(client.get("/api/system"), "internal", 500)
    written = services.paths.log.read_text("utf-8")
    assert "Traceback" in written and "the reason" in written


def test_stop_twice(services):
    before = len(logging.getLogger().handlers)
    services.stop()
    services.stop()
    assert len(logging.getLogger().handlers) == before - 1
