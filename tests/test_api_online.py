"""YouTube Music pages, downloads, settings and the system routes."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from test_api_fixtures import *  # noqa: F403

from soloq import __version__
from soloq.api.shell import NoShell, PlayerStatus
from soloq.services import links
from soloq.services.errors import OnlineError

# -- YouTube Music -----------------------------------------------------------


def test_search(client, services):
    assert set(client.get("/api/yt/search", params={"q": " a  b "}).json()) == {"songs", "artists", "albums", "playlists"}
    client.get("/api/yt/search", params={"q": "x", "type": "albums"})
    assert services.yt.calls == [("search", "a b", "all"), ("search", "x", "albums")]


@pytest.mark.parametrize("query", [{}, {"q": " "}, {"q": "x", "type": "videos"}, {"q": "x" * 201}])
def test_search_validation(client, query):
    refused(client.get("/api/yt/search", params=query), "invalid", 400)


def test_suggest(client, services):
    assert client.get("/api/yt/suggest?q=on").json() == ["one"]
    assert client.get("/api/yt/suggest").json() == []
    assert services.yt.calls == [("suggest", "on")]


def test_pages(client, services):
    for kind, ref in (("artist", "UC1"), ("album", "MPRE1"), ("playlist", "PL1")):
        assert client.get(f"/api/yt/{kind}/{ref}").json() == {"id": ref}
    refused(client.get("/api/yt/album/a%20b"), "invalid", 400)
    refused(client.get("/api/yt/song/a"), "not_found", 404)


def test_resolve(client, services, monkeypatch):
    monkeypatch.setattr(links, "resolve", lambda yt, text: {"kind": "album", "id": text, "same": yt is services.yt})
    link = "https://music.youtube.com/watch?v=aaaaaaaaaaa&list=PL1"
    assert client.get("/api/yt/resolve", params={"url": f" {link} "}).json() == {"kind": "album", "id": link, "same": True}
    refused(client.get("/api/yt/resolve"), "invalid", 400)


def test_recommendations(client):
    assert client.get("/api/recommendations").json() == {"tracks": [], "basedOn": [], "updated": None}


@pytest.mark.parametrize(("code", "status"), [("offline", 503), ("youtube", 502), ("not_found", 404), ("invalid", 400)])
def test_online_errors(client, services, code, status):
    services.yt.answers["search"] = OnlineError(code, "Plain words.")
    response = client.get("/api/yt/search?q=x")
    refused(response, code, status)
    assert response.json()["message"] == "Plain words."


def test_unexpected_errors_stay_in_the_log(client, services, caplog):
    services.yt.answers["search"] = RuntimeError("secret detail")
    with caplog.at_level(logging.ERROR):
        response = client.get("/api/yt/search?q=x")
    refused(response, "internal", 500)
    assert "secret" not in response.text
    assert "secret detail" in caplog.text and "Traceback" in caplog.text


def test_unknown_address_and_method(client):
    refused(client.get("/api/nothing"), "not_found", 404)
    refused(client.get("/api/tracks/like"), "not_found", 404)
    refused(client.post("/"), "invalid", 405)


# -- downloads ---------------------------------------------------------------


def test_download(client, services):
    odd = {**online_track(), "title": " A \n b ", "extra": 1, "thumb": "file:///c:/x", "artists": [{"name": ""}, "x", {"name": "N", "id": "../"}]}
    assert client.post("/api/downloads", json={"tracks": [odd]}).json() == {"queued": 1, "duplicates": [], "playlistId": None}
    [(_, [sent], options)] = services.downloader.calls
    assert options == {"playlist_id": None, "force": False}
    assert sent == online_track(title="A b", artists=[{"name": "N", "id": None}])


def test_download_needs_rights(client, services):
    services.settings.update({"rights_ack": False})
    body = {"tracks": [online_track()], "playlist": {"name": "Imported", "sourceId": "PL1"}}
    refused(client.post("/api/downloads", json=body), "rights_required", 409)
    assert services.downloader.calls == [] and services.playlists.all() == []


def test_download_into_a_playlist(client, services):
    body = {"tracks": [online_track()], "playlist": {"name": "Imported", "sourceId": "PL1"}, "force": True}
    first = client.post("/api/downloads", json=body).json()["playlistId"]
    assert services.events.last("playlist")["sourceId"] == "PL1"
    assert client.post("/api/downloads", json=body).json()["playlistId"] == first
    assert client.post("/api/downloads", json={**body, "playlist": {"id": first}}).json()["playlistId"] == first
    assert len(services.playlists.all()) == 1
    assert services.downloader.calls[-1][-1] == {"playlist_id": first, "force": True}


@pytest.mark.parametrize(
    "body",
    [{}, {"tracks": []}, {"tracks": "x"}, {"tracks": [{}]}, {"tracks": [{"videoId": "short"}]}, {"tracks": [{"videoId": "a" * 10 + "/"}]},
     {"tracks": [online_track()], "force": "yes"}, {"tracks": [online_track()], "playlist": 3}, {"tracks": [online_track()], "playlist": {}},
     {"tracks": [online_track()], "playlist": {"id": "1"}}, {"tracks": [online_track()], "playlist": {"name": "x", "sourceId": "a b"}}],
)  # fmt: skip
def test_download_validation(client, services, body):
    refused(client.post("/api/downloads", json=body), "invalid", 400)
    assert services.downloader.calls == [] and services.playlists.all() == []


def test_download_into_unknown_playlist(client):
    refused(client.post("/api/downloads", json={"tracks": [online_track()], "playlist": {"id": 5}}), "not_found", 404)


def test_queue_actions(client, services):
    for action in ("pause", "resume", "cancel", "retry", "force"):
        assert client.post(f"/api/downloads/7/{action}").json() == {}
    for action in ("pause", "resume", "clear"):
        assert client.post(f"/api/downloads/{action}").json() == {}
    assert services.downloader.calls == [
        ("pause", 7), ("resume", 7), ("cancel", 7), ("retry", 7), ("force", 7), ("pause_all",), ("resume_all",), ("clear_finished",),
    ]  # fmt: skip
    refused(client.post("/api/downloads/7/clear"), "invalid", 400)
    refused(client.post("/api/downloads/cancel"), "invalid", 400)


# -- system ------------------------------------------------------------------


def test_bootstrap(client, services, add_track):
    add_track()
    data = client.get("/api/bootstrap").json()
    assert set(data) == {
        "version", "desktop", "ffmpeg", "library", "playlists", "settings", "player", "downloads", "update", "tools",
    }  # fmt: skip
    assert data["version"] == __version__ and data["desktop"] is True and data["player"] is None
    assert [len(data["library"][kind]) for kind in ("tracks", "albums", "artists")] == [1, 1, 1]
    assert data["downloads"] == {"paused": False, "jobs": []}


def test_settings(client, services):
    values = client.patch("/api/settings", json={"crossfade": 7, "parallel_downloads": 3}).json()
    assert values["crossfade"] == 7 and values == services.events.last("settings")
    assert services.downloader.calls == [("wake",)]


@pytest.mark.parametrize("body", [{"crossfade": 13}, {"mp3_quality": "999"}, {"background_play": 1}, {"nope": 1}, {"music_dir": "relative"}, []])
def test_settings_validation(client, services, body):
    refused(client.patch("/api/settings", json=body), "invalid", 400)
    assert services.events.sent == []


def test_pick_folder(client, shell, tmp_path):
    assert client.post("/api/settings/pick-folder").json() == {"path": None}
    shell.folder = "D:\\Music"
    assert client.post("/api/settings/pick-folder").json() == {"path": "D:\\Music"}
    assert shell.calls[0] == ("pick", tmp_path / "music")


def test_move_library(client, services):
    assert client.post("/api/settings/move-library", json={"path": "D:\\Music"}).json() == {}
    assert services.maintenance.calls == [("move_library", "D:\\Music")]
    refused(client.post("/api/settings/move-library", json={}), "invalid", 400)


def test_system(client, add_track):
    add_track()
    data = client.get("/api/system").json()
    assert set(data) == {"tracks", "bytes", "freeBytes", "ffmpeg", "engine"}
    assert (data["tracks"], data["bytes"]) == (1, 1000) and data["freeBytes"] > 0
    assert set(data["engine"]) == {"current", "latest", "restartNeeded"}


def test_engine(client):
    assert client.post("/api/system/engine", json={"action": "check"}).json()["restartNeeded"] is False
    assert client.post("/api/system/engine", json={"action": "update"}).json()["restartNeeded"] is True
    refused(client.post("/api/system/engine", json={"action": "remove"}), "invalid", 400)


def test_clear_history(client, services, add_track):
    track_id = add_track()
    client.post(f"/api/tracks/{track_id}/play")
    assert client.post("/api/history/clear").json() == {}
    assert services.events.last("library")["tracks"][0]["plays"] == 0
    assert services.events.last("recommendations")["tracks"] == []


def test_player_state_is_kept(client):
    state = {"queue": [1, 2], "position": 12.5, "name": "ž"}
    assert client.put("/api/player", json=state).json() == {}
    assert client.get("/api/bootstrap").json()["player"] == state


def test_player_status(client, shell):
    assert client.post("/api/player/status", json={"playing": True, "title": "T", "artist": None}).json() == {}
    assert shell.status == PlayerStatus(True, "T", "")
    client.post("/api/player/status", json={"playing": True, "title": "T", "liked": True})
    assert shell.status == PlayerStatus(True, "T", "", True)
    refused(client.post("/api/player/status", json={"playing": True, "liked": "yes"}), "invalid", 400)
    refused(client.post("/api/player/status", json={"title": "T"}), "invalid", 400)


def test_window(client, shell):
    assert client.post("/api/window/fullscreen", json={"on": True}).json() == {}
    assert client.post("/api/window/show").json() == {}
    assert shell.calls == [("fullscreen", True), "show"]
    refused(client.post("/api/window/fullscreen", json={"on": 1}), "invalid", 400)


def test_without_a_window():
    shell = NoShell()
    shell.player_changed(PlayerStatus(True))
    for call in (shell.show, lambda: shell.fullscreen(True), lambda: shell.pick_folder(Path()), lambda: shell.reveal(Path())):
        with pytest.raises(ApiError) as caught:
            call()
        assert caught.value.code == "invalid"


# -- playing without a download --------------------------------------------------


def test_prepare_a_stream(client, services):
    assert client.post("/api/yt/stream/aaaaaaaaaaa").json() == {}
    assert services.streams.calls == [("prepare", "aaaaaaaaaaa")]
    refused(client.post("/api/yt/stream/short"), "invalid", 400)
    services.streams.answers["prepare"] = OnlineError("youtube", "This is private.")
    refused(client.post("/api/yt/stream/aaaaaaaaaaa"), "youtube", 502)


def test_stream(client, services):
    response = client.get("/media/online/aaaaaaaaaaa", headers={"Range": "bytes=5-"})
    assert (response.status_code, response.content) == (206, b"sound")
    assert response.headers["content-range"] == "bytes 5-9/500"
    assert response.headers["content-type"] == "audio/webm"
    client.get("/media/online/aaaaaaaaaaa", headers={"Range": "bytes=5-20"})
    client.get("/media/online/aaaaaaaaaaa")
    assert [call[2:] for call in services.streams.calls] == [(5, None), (5, 20), (0, None)]
    refused(client.get("/media/online/aaaaaaaaaaa", headers={"Range": "bytes=-5"}), "invalid", 400)
    refused(client.get("/media/online/../../x"), "not_found", 404)


def test_cover_color(client, services, monkeypatch):
    monkeypatch.setattr(services.covers, "_get", lambda url: picture())
    url = "https://yt3.googleusercontent.com/cover"
    assert client.get("/api/yt/color", params={"url": url}).json()["color"].startswith("#")
    monkeypatch.undo()
    refused(client.get("/api/yt/color", params={"url": "https://example.com/x.jpg"}), "invalid", 400)
    assert services.covers.color(url), "remembered"


def test_songs_of_a_shared_playlist(client, services):
    services.yt.songs = lambda ids: [{"videoId": id} for id in ids]
    assert client.post("/api/yt/songs", json={"ids": ["a" * 11]}).json() == [{"videoId": "a" * 11}]
    for bad in ({}, {"ids": []}, {"ids": ["a"]}, {"ids": [5]}, {"ids": ["a" * 11] * 1001}):
        refused(client.post("/api/yt/songs", json=bad), "invalid", 400)


def test_lyrics(client, services):
    fake = {name: staticmethod(lambda *asked, name=name: {name: asked}) for name in ("get", "words")}
    services.lyrics = type("Fake", (), fake)
    path = f"/api/lyrics/{'a' * 11}"
    query = {"title": " A  b", "artists": "C\n D  e\n", "duration": "3.5"}
    assert client.get(path, params=query).json() == {"get": ["a" * 11, "A b", ["C", "D e"], 3.5]}
    assert client.get(path, params={**query, "words": "1"}).json() == {"words": ["a" * 11, "A b", ["C", "D e"], 3.5]}
    assert client.get(path).json() == {"get": ["a" * 11, "", [], None]}
    refused(client.get("/api/lyrics/short"), "invalid", 400)
