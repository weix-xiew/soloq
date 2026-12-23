"""Tracks, audio files and covers."""

from __future__ import annotations

import pytest
from test_api_fixtures import *  # noqa: F403

from soloq.services import tags


def track(services, track_id):
    return services.library.tracks([track_id])[0]


def test_like(client, services, add_track):
    first, second = add_track(), add_track("bbbbbbbbbbb", "Other")
    assert client.post("/api/tracks/like", json={"ids": [first, second, first], "liked": True}).json() == {}
    assert track(services, first)["liked"] and track(services, second)["liked"]
    assert [t["id"] for t in services.events.last("library")["tracks"]] == [first, second]
    client.post("/api/tracks/like", json={"ids": [first], "liked": False})
    assert track(services, first)["liked"] is None


@pytest.mark.parametrize(
    "body",
    [None, [], {}, {"ids": 1, "liked": True}, {"ids": ["1"], "liked": True}, {"ids": [True], "liked": True}, {"ids": [-1], "liked": True},
     {"ids": [2**63], "liked": True}, {"ids": [1.0], "liked": True}, {"ids": [1], "liked": 1}, {"ids": [1]}],
)  # fmt: skip
def test_like_validation(client, services, body):
    refused(client.post("/api/tracks/like", json=body), "invalid", 400)
    assert services.events.sent == []


@pytest.mark.parametrize("data", [b"", b"{", b"\xff\xfe", b'{"ids": NaN}', b"[" * 100_000])
def test_not_json(client, data):
    refused(client.post("/api/tracks/like", content=data), "invalid", 400)


def test_edit_changes_library_and_file(client, services, add_track, monkeypatch):
    written = {}
    monkeypatch.setattr(tags, "write", lambda path, **values: written.update(values, path=path))
    track_id = add_track()
    body = {"title": "  New \n title ", "artists": ["One", "Two", "One"], "album": "Else"}
    assert client.patch(f"/api/tracks/{track_id}", json=body).json() == {}
    changed = track(services, track_id)
    assert (changed["title"], changed["artist"]) == ("New title", "One, Two")
    assert services.events.last("library")["albums"][0]["title"] == "Else"
    assert written["title"] == "New title" and written["artists"] == ["One", "Two"] and written["album"] == "Else"
    assert written["track_no"] == 3 and written["video_id"] == "aaaaaaaaaaa" and written["path"] == services.library.path(track_id)


def test_edit_really_writes_tags(client, services, add_track):
    from mutagen.id3 import ID3

    track_id = add_track()
    assert client.patch(f"/api/tracks/{track_id}", json={"title": "T", "artists": ["A"], "album": None}).status_code == 200
    saved = ID3(services.library.path(track_id))
    assert str(saved["TIT2"]) == "T" and "TALB" not in saved
    assert track(services, track_id)["albumId"] is None


def test_edit_reports_a_locked_file(client, services, add_track, monkeypatch):
    def locked(*args, **kwargs):
        raise PermissionError("C:/secret")

    monkeypatch.setattr(tags, "write", locked)
    track_id = add_track()
    response = client.patch(f"/api/tracks/{track_id}", json={"title": "T", "artists": ["A"], "album": None})
    refused(response, "invalid", 400)
    assert "secret" not in response.text
    assert track(services, track_id)["title"] == "T"


@pytest.mark.parametrize(
    "body",
    [{"title": " ", "artists": ["A"]}, {"title": "T", "artists": []}, {"title": "T", "artists": "A"}, {"title": "T", "artists": [""]},
     {"title": "T" * 201, "artists": ["A"]}, {"title": 5, "artists": ["A"]}, {"title": "T", "artists": ["A"], "album": 3}],
)  # fmt: skip
def test_edit_validation(client, add_track, body):
    refused(client.patch(f"/api/tracks/{add_track()}", json=body), "invalid", 400)


@pytest.mark.parametrize("path", ["/api/tracks/99/play", "/api/tracks/99/reveal", "/api/tracks/99/redownload", f"/api/tracks/{10**30}/play"])
def test_unknown_track(client, path):
    refused(client.post(path), "not_found", 404)


def test_edit_unknown_track(client):
    refused(client.patch("/api/tracks/99", json={"title": "T", "artists": ["A"]}), "not_found", 404)


def test_delete(client, services):
    assert client.post("/api/tracks/delete", json={"ids": [4, 5]}).json() == {}
    assert services.maintenance.calls == [("delete_tracks", [4, 5])]


def test_play(client, services, add_track):
    track_id = add_track()
    assert client.post(f"/api/tracks/{track_id}/play").json() == {}
    assert services.events.last("library")["tracks"][0]["plays"] == 1


def test_redownload(client, services, add_track):
    track_id = add_track(data=None)
    assert client.post(f"/api/tracks/{track_id}/redownload").json() == {}
    [(name, tracks, options)] = services.downloader.calls
    assert name == "enqueue" and options == {"force": True}
    assert tracks == [online_track(album={"name": "Album", "id": "MPRE1"}, year=2020, trackNo=3)]
    assert services.events.last("library")["tracks"][0]["missing"] is True


def test_redownload_needs_rights(client, services, add_track):
    services.settings.update({"rights_ack": False})
    refused(client.post(f"/api/tracks/{add_track(data=None)}/redownload"), "rights_required", 409)


def test_redownload_when_the_file_is_back(client, services, add_track):
    track_id = add_track()
    services.library.set_missing([(track_id, True)])
    assert client.post(f"/api/tracks/{track_id}/redownload").status_code == 200
    assert services.downloader.calls == []
    assert track(services, track_id)["missing"] is False


def test_reveal(client, services, shell, add_track):
    track_id = add_track()
    assert client.post(f"/api/tracks/{track_id}/reveal").json() == {}
    assert shell.calls == [("reveal", services.library.path(track_id))]


def test_reveal_missing_file(client, services, shell, add_track):
    track_id = add_track(data=None)
    refused(client.post(f"/api/tracks/{track_id}/reveal"), "not_found", 404)
    assert shell.calls == [] and track(services, track_id)["missing"] is True


# -- audio -------------------------------------------------------------------


def test_media(client, add_track):
    data = bytes(range(250)) * 4
    track_id = add_track(data=data)
    response = client.get(f"/media/{track_id}")
    assert response.status_code == 200 and response.content == data
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.headers["accept-ranges"] == "bytes"


@pytest.mark.parametrize(
    ("wanted", "start", "end"), [("bytes=0-", 0, 1000), ("bytes=990-", 990, 1000), ("bytes=10-19", 10, 20), ("bytes=-5", 995, 1000)]
)
def test_media_range(client, add_track, wanted, start, end):
    data = bytes(range(250)) * 4
    response = client.get(f"/media/{add_track(data=data)}", headers={"Range": wanted})
    assert response.status_code == 206
    assert response.content == data[start:end]
    assert response.headers["content-range"] == f"bytes {start}-{end - 1}/1000"


def test_media_long_file_comes_in_pieces(client, add_track):
    size = 5 * 1024 * 1024
    track_id = add_track(data=bytes(size))
    position, answers = 0, 0
    while position < size:
        response = client.get(f"/media/{track_id}", headers={"Range": f"bytes={position}-"})
        assert response.status_code == 206
        assert response.headers["content-range"].startswith(f"bytes {position}-") and response.headers["content-range"].endswith(f"/{size}")
        position += len(response.content)
        answers += 1
    assert (position, answers) == (size, 3)


def test_media_range_outside(client, add_track):
    response = client.get(f"/media/{add_track()}", headers={"Range": "bytes=5000-"})
    assert response.status_code == 416
    assert response.headers["content-range"] == "bytes */1000"


def test_media_missing_file(client, services, add_track):
    track_id = add_track(data=None)
    refused(client.get(f"/media/{track_id}"), "not_found", 404)
    assert track(services, track_id)["missing"] is True
    assert services.events.last("library")["tracks"][0]["missing"] is True


@pytest.mark.parametrize("path", ["/media/99", "/media/abc", "/media/-1", f"/media/{10**30}"])
def test_media_unknown(client, path):
    refused(client.get(path), "not_found", 404)


# -- covers ------------------------------------------------------------------


def test_cover(client, services):
    cover_id, _ = services.covers.save(picture())
    large, small = client.get(f"/covers/{cover_id}"), client.get(f"/covers/{cover_id}?s")
    assert large.headers["content-type"] == small.headers["content-type"] == "image/jpeg"
    assert "immutable" in large.headers["cache-control"]
    assert large.content != small.content
    assert client.get(f"/covers/{cover_id}?s=1").content == small.content


@pytest.mark.parametrize("cover_id", ["0123456789abcdef", "ABCDEF", "..%5clibrary", "zz", "a" * 65])
def test_cover_unknown(client, cover_id):
    refused(client.get(f"/covers/{cover_id}"), "not_found", 404)
