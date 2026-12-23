"""User playlists and their pictures."""

from __future__ import annotations

import pytest
from test_api_fixtures import *  # noqa: F403

from soloq.api.http import MAX_BODY


@pytest.fixture
def playlist(client):
    return client.post("/api/playlists", json={"name": "Mine"}).json()


def test_create(client, services, add_track):
    first, second = add_track(), add_track("bbbbbbbbbbb")
    created = client.post("/api/playlists", json={"name": "  Late   night ", "trackIds": [second, first, 99]}).json()
    assert created["name"] == "Late night" and created["trackIds"] == [second, first]
    assert services.events.last("playlist") == created


@pytest.mark.parametrize("body", [{}, {"name": ""}, {"name": "   "}, {"name": 3}, {"name": "x" * 201}, {"name": "x", "trackIds": "1"}, {"name": "x", "trackIds": [None]}])
def test_create_validation(client, services, body):
    refused(client.post("/api/playlists", json=body), "invalid", 400)
    assert services.playlists.all() == []


def test_rename_and_delete(client, services, playlist):
    path = f"/api/playlists/{playlist['id']}"
    assert client.patch(path, json={"name": "New"}).json() == {}
    assert services.events.last("playlist")["name"] == "New"
    refused(client.patch(path, json={"name": " "}), "invalid", 400)
    assert client.delete(path).json() == {}
    assert services.events.last("playlist.removed") == {"id": playlist["id"]}
    refused(client.delete(path), "not_found", 404)


def test_tracks(client, services, playlist, add_track):
    path = f"/api/playlists/{playlist['id']}"
    a, b, c = add_track(), add_track("bbbbbbbbbbb"), add_track("ccccccccccc")
    assert client.post(f"{path}/tracks", json={"ids": [a, b, c]}).json() == {"added": 3}
    assert client.post(f"{path}/tracks", json={"ids": [a]}).json() == {"added": 0}
    assert client.put(f"{path}/order", json={"ids": [c, a, b]}).json() == {}
    assert services.events.last("playlist")["trackIds"] == [c, a, b]
    assert client.post(f"{path}/remove", json={"ids": [a]}).json() == {}
    assert services.events.last("playlist")["trackIds"] == [c, b]


def test_sidebar_order(client, services):
    ids = [client.post("/api/playlists", json={"name": name}).json()["id"] for name in "abc"]
    assert client.put("/api/playlists/order", json={"ids": ids[::-1]}).json() == {}
    assert services.events.last("playlists.order") == {"ids": ids[::-1]}
    assert [p["id"] for p in client.get("/api/bootstrap").json()["playlists"]] == ids[::-1]


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [("PATCH", "", {"name": "x"}), ("DELETE", "", None), ("POST", "/tracks", {"ids": [1]}), ("POST", "/remove", {"ids": [1]}),
     ("PUT", "/order", {"ids": [1]}), ("DELETE", "/cover", None), ("GET", "/recommendations", None)],
)  # fmt: skip
def test_unknown_playlist(client, method, path, body):
    refused(client.request(method, f"/api/playlists/77{path}", json=body), "not_found", 404)


def test_recommendations(client, services, playlist):
    path = f"/api/playlists/{playlist['id']}/recommendations"
    assert client.get(path).json() == {"tracks": [], "basedOn": ["Artist"]}
    client.get(f"{path}?more=1")
    asked = [("for_playlist", playlist["id"], {"more": more}) for more in (False, True)]
    assert services.recommendations.calls == asked


def test_cover(client, services, playlist):
    path = f"/api/playlists/{playlist['id']}/cover"
    assert client.put(path, content=picture()).json() == {}
    changed = services.events.last("playlist")
    assert changed["cover"] and changed["color"]
    assert client.get(f"/covers/{changed['cover']}").status_code == 200
    assert client.delete(path).json() == {}
    assert services.events.last("playlist")["cover"] is None


@pytest.mark.parametrize("data", [b"", b"no picture", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"\x89PNG\r\n\x1a\n" + bytes(50)])
def test_cover_has_to_be_a_picture(client, services, playlist, data):
    refused(client.put(f"/api/playlists/{playlist['id']}/cover", content=data), "invalid", 400)
    assert services.playlists.get(playlist["id"])["cover"] is None


def test_cover_size_limit(client, playlist):
    path = f"/api/playlists/{playlist['id']}/cover"
    refused(client.put(path, content=picture() + bytes(MAX_BODY)), "invalid", 413)
    padded = picture()
    assert client.put(path, content=padded + bytes(MAX_BODY - len(padded))).status_code == 200
