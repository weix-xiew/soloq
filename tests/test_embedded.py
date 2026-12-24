"""The core the way the iPhone app uses it: in the same process, without a network."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from conftest import online

from soloq import embedded


@pytest.fixture
def core(tmp_path):
    embedded.start(str(tmp_path / "Slovenčina").encode())
    yield embedded._core
    embedded._core.stop()
    embedded._core = None


def ask(method: str, path: str, body: object = None) -> tuple[dict, bytes]:
    head = json.dumps({"method": method, "path": path}).encode()
    answer = embedded.request(head + b"\n" + (b"" if body is None else json.dumps(body).encode()))
    info, _, data = answer.partition(b"\n")
    return json.loads(info), data


def test_requests_and_events(core):
    head, data = ask("GET", "/api/bootstrap")
    assert head == {"status": 200, "type": "application/json"}
    assert json.loads(data)["playlists"] == []

    head, data = ask("POST", "/api/playlists", {"name": "Večer\nv aute"})
    assert head["status"] == 200, data
    assert ask("GET", "/api/yt/search?q=")[0]["status"] == 400
    assert ask("GET", "/nothing%20here")[0]["status"] == 404


def test_events_arrive_in_order(core):
    assert embedded.next_event(b"") == b'{"event": "ready"}\nnull'
    core.services.events.publish("first", {"a": "č\n"})
    core.services.events.publish("second")
    head, _, data = embedded.next_event(b"").partition(b"\n")
    assert (json.loads(head), json.loads(data)) == ({"event": "first"}, {"a": "č\n"})
    assert embedded.next_event(b"") == b'{"event": "second"}\nnull'


def test_library_survives_a_move(tmp_path):
    before, after = tmp_path / "a", tmp_path / "somewhere else"
    first = embedded.Core(before)
    song = Path(first.services.settings["music_dir"]) / "Artist 1" / "Song 1.m4a"
    song.parent.mkdir(parents=True)
    song.write_bytes(b"sound")
    track = first.services.library.add(online(1), path=song, size=5, quality="m4a", cover=None, color=None)
    first.stop()
    shutil.move(before, after)

    second = embedded.Core(after)
    try:
        assert second.services.library.path(track) == after / "music" / "Artist 1" / "Song 1.m4a"
        assert second.request("GET", f"/media/{track}") == (200, "audio/mp4", b"sound")
        assert second.services.settings["music_dir"] == str(after / "music")
    finally:
        second.stop()
