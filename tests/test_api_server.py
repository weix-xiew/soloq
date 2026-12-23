"""The real server on a real port: events, shutdown, and what a test client can't show."""

from __future__ import annotations

import json
import socket
import threading
import time

import httpx
import pytest
from test_api_fixtures import *  # noqa: F403

from soloq.api.app import create_app
from soloq.api.security import Session
from soloq.api.server import Server


@pytest.fixture
def running(services, shell, tmp_path):
    server = next(filter(None, map(_try_port, range(8700, 8720))))
    session = Session(server.port)
    server.start(create_app(services, session, shell, tmp_path), services.events)
    with httpx.Client(base_url=session.origin, cookies={session.cookie: session.token}, timeout=5) as client:
        yield server, session, client
    server.stop()


def _try_port(port: int) -> Server | None:
    try:
        return Server(port)
    except OSError:
        return None


def _events(lines, count):
    """The next `count` events as (name, data)."""
    found = []
    name = None
    for line in lines:
        if line.startswith("event: "):
            name = line[7:]
        elif line.startswith("data: "):
            found.append((name, json.loads(line[6:])))
            if len(found) == count:
                return found
    return found


def test_events_arrive(running, services):
    _, _, client = running
    with client.stream("GET", "/api/events") as stream:
        assert stream.headers["content-type"].startswith("text/event-stream")
        assert "default-src 'self'" in stream.headers["content-security-policy"]
        lines = stream.iter_lines()
        assert _events(lines, 1) == [("ready", None)]
        client.patch("/api/settings", json={"crossfade": 2})
        services.events.publish("player", {"action": "next"})
        [(first, values), second] = _events(lines, 2)
        assert first == "settings" and values["crossfade"] == 2
        assert second == ("player", {"action": "next"})


def test_stopping_with_an_open_event_stream(running):
    server, _, client = running
    ended = threading.Event()
    ready = threading.Event()

    def listen():
        with client.stream("GET", "/api/events") as stream:
            for _ in stream.iter_lines():
                ready.set()
        ended.set()

    threading.Thread(target=listen, daemon=True).start()
    assert ready.wait(3)
    started = time.monotonic()
    server.stop()
    assert time.monotonic() - started < 1
    assert ended.wait(1)
    server.stop()  # harmless


def test_other_requests_run_while_one_is_slow(running, services):
    _, _, client = running
    release = threading.Event()
    services.yt.answers["slow"] = None
    services.yt.search = lambda *args: release.wait(4) and {}
    slow = threading.Thread(target=lambda: client.get("/api/yt/search?q=x"), daemon=True)
    slow.start()
    started = time.monotonic()
    assert client.get("/api/system").status_code == 200
    assert time.monotonic() - started < 1
    release.set()
    slow.join(3)


def test_no_sign_in_no_server_name(running):
    _, session, _ = running
    response = httpx.get(f"{session.origin}/api/bootstrap")
    assert response.status_code == 403
    assert "server" not in response.headers


def test_port_is_ours_alone(running):
    server, _, _ = running
    with pytest.raises(OSError):
        Server(server.port)
    other = Server(preferred=server.port)
    assert other.port != server.port
    other.stop()
    with socket.socket() as intruder:
        intruder.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        with pytest.raises(OSError):
            intruder.bind(("127.0.0.1", server.port))
