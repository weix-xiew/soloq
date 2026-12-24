"""What the iPhone app may ask for, and that nobody else gets an answer."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from test_api_fixtures import *  # noqa: F403
from test_api_fixtures import online_track, picture

from soloq.api import phone
from soloq.api.phone import PhoneLink, sign


class Phone:
    """Signs its requests the way the app does."""

    def __init__(self, link: str) -> None:
        query = {name: values[0] for name, values in parse_qs(urlsplit(link).query).items()}
        self.key, self.hosts = query["k"], query["h"].split(",")
        self.http = httpx.Client(base_url=f"http://127.0.0.1:{query['p']}", timeout=5)

    def ask(self, path, body=None, headers=None):
        method, data = ("GET", b"") if body is None else ("POST", json.dumps(body).encode())
        signed = {"X-SoloQ-Sign": sign(self.key, method, path, data), "X-SoloQ-Phone": "Test phone", **(headers or {})}
        return self.http.request(method, path, content=data, headers=signed)


@pytest.fixture(autouse=True)
def only_here(monkeypatch):
    """Listening on the network would make Windows ask the person at the computer."""
    monkeypatch.setattr(phone, "EVERYWHERE", "127.0.0.1")


@pytest.fixture
def link(services):
    link = PhoneLink(services)
    link.turn_on()
    yield link
    link.stop()


@pytest.fixture
def handset(link):
    handset = Phone(link.status()["link"])
    yield handset
    handset.http.close()


@pytest.fixture
def track_id(services, tmp_path):
    path = tmp_path / "Song.mp3"
    path.write_bytes(bytes(range(250)) * 4)
    cover, color = services.covers.save(picture())
    return services.library.add(online_track(), path=path, size=1000, quality="320", cover=cover, color=color)


def test_signature_is_the_one_the_app_makes():
    # The same example is in ios/SoloQTests, so that both sides keep agreeing.
    assert sign("AAECAwQFBgcICQoLDA0ODw", "POST", "/phone/changes?a=1", b'{"x":1}') == (
        "bab3a246a8bd044e950ef07455f6468e0db5207b8f7e7e8a718a26ddaa0b8c62"
    )


def test_copying_the_library(services, handset, track_id):
    playlist = services.playlists.create("Mix")
    services.playlists.add(playlist, [track_id])
    data = handset.ask("/phone/library").json()
    assert [t["id"] for t in data["tracks"]] == [track_id] and data["playlists"][0]["trackIds"] == [track_id]
    assert data["library"] and data["port"] and data["hosts"] == handset.hosts
    whole = handset.ask(f"/phone/tracks/{track_id}")
    assert whole.status_code == 200 and len(whole.content) == 1000
    rest = handset.ask(f"/phone/tracks/{track_id}", headers={"Range": "bytes=900-"})
    assert rest.status_code == 206 and rest.content == whole.content[900:]
    assert handset.ask(f"/phone/covers/{data['tracks'][0]['cover']}").headers["content-type"] == "image/jpeg"
    assert services.events.last("phone")["seen"]["name"] == "Test phone"


def test_songs_without_a_file_stay_out(services, handset, track_id):
    services.library.set_missing([(track_id, True)])
    assert handset.ask("/phone/library").json()["tracks"] == []


def test_changes_from_the_phone_count_once(services, handset, track_id):
    body = {"batch": "one", "likes": {str(track_id): True}, "plays": [[track_id, 1000], [track_id, 2000], [999, 5]]}
    for _ in range(2):
        assert handset.ask("/phone/changes", body).status_code == 200
    track = services.library.tracks([track_id])[0]
    assert track["liked"] and track["plays"] == 2 and track["lastPlayed"] == 2000
    assert handset.ask("/phone/changes", {"batch": "two", "likes": {str(track_id): False}}).status_code == 200
    assert services.library.tracks([track_id])[0]["liked"] is None


@pytest.mark.parametrize("body", [{}, {"batch": "x", "likes": []}, {"batch": "x", "plays": {}}, [1]])
def test_nonsense_is_refused(handset, body):
    assert handset.ask("/phone/changes", body).status_code == 400


def test_nobody_gets_in_without_the_key(link, handset, track_id):
    for path in ("/phone/hello", "/phone/library", f"/phone/tracks/{track_id}", "/", "/api/bootstrap"):
        assert handset.http.get(path).status_code == 403
    signature = sign(handset.key, "GET", "/phone/hello")
    assert handset.http.get("/phone/hello", headers={"X-SoloQ-Sign": signature}).status_code == 200
    assert handset.http.get("/phone/library", headers={"X-SoloQ-Sign": signature}).status_code == 403
    link.renew()
    assert handset.ask("/phone/hello").status_code == 403


def test_only_the_phone_part_is_reachable(handset):
    assert handset.ask("/api/bootstrap").status_code == 404
    assert handset.ask("/phone/covers/..%2f..%2flibrary.db").status_code == 404


def test_it_is_off_until_turned_on_and_remembers(services):
    link = PhoneLink(services)
    link.start()
    assert link.status() == {"on": False, "error": None, "seen": None, "link": None}
    link.turn_on()
    before = link.status()["link"]
    link.stop()
    again = PhoneLink(services)
    again.start()
    assert again.status()["link"] == before
    again.turn_off()
    assert again.status()["link"] is None
    last = PhoneLink(services)
    last.start()
    assert last.status()["on"] is False


def test_addresses_are_private_and_end_with_the_name():
    *numbers, name = phone.addresses()
    assert name.endswith(".local") and len(numbers) <= 3 and "127.0.0.1" not in numbers


def test_switch_in_the_window(client):
    assert client.get("/api/phone").json()["on"] is False
    assert client.post("/api/phone", json={"action": "on"}).json()["link"].startswith("soloq://pair?h=")
    assert client.post("/api/phone", json={"action": "off"}).json()["on"] is False
    assert client.post("/api/phone", json={"action": "fly"}).status_code == 400
