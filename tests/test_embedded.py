"""The core the way the iPhone app uses it: in the same process, without a network."""

from __future__ import annotations

import json

import pytest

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
