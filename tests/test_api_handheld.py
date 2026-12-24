"""Taking over music from the computer, the way the iPhone app does it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import picture

from soloq import embedded
from soloq.api import handheld
from soloq.services import mp4, streams
from soloq.services.errors import OnlineError


@pytest.fixture
def phone(tmp_path):
    core = embedded.Core(tmp_path / "phone")
    yield core
    core.stop()


def ask(core, method, path, body=None):
    status, _, data = core.request(method, path, b"" if body is None else json.dumps(body).encode())
    return status, json.loads(data)


def song(id, **changes):
    return {
        "id": id, "videoId": f"video{id:06d}", "title": f"Song {id}", "artist": "AC/DC", "artistIds": [7], "albumId": 3, "trackNo": id,
        "duration": 60.5, "size": 5, "quality": "320", "cover": "aa", "color": "#112233", "added": 1000 + id, "liked": None, "plays": 2,
        "lastPlayed": 5000, "missing": False, **changes,
    }  # fmt: skip


def snapshot(*tracks, playlists=()):
    return {
        "library": "pc", "tracks": list(tracks), "albums": [{"id": 3, "title": "Album", "artist": "AC/DC", "year": 1980, "ytId": "MPRE"}],
        "artists": [{"id": 7, "name": "AC/DC", "image": "bb", "ytId": "UC1"}],
        "playlists": [{"id": 9, "name": name, "cover": None, "color": None, "trackIds": ids} for name, ids in playlists],
    }  # fmt: skip


def copy(core, tmp_path, whole, **extra):
    status, plan = ask(core, "POST", "/api/local/plan", {**whole, **extra})
    assert status == 200, plan
    for cover in plan["covers"]:
        file = tmp_path / f"{cover}.jpg"
        file.write_bytes(picture((200, 30, 30) if cover == "aa" else (30, 30, 200)))
        assert ask(core, "POST", "/api/local/cover", {"id": cover, "file": str(file)})[0] == 200
        assert not file.exists()
    for id in plan["songs"]:
        file = tmp_path / f"{id}.tmp"
        file.write_bytes(b"sound")
        track = next(t for t in whole["tracks"] if t["id"] == id)
        answer = ask(core, "POST", "/api/local/song", {"track": track, "album": whole["albums"][0], "artists": whole["artists"], "file": str(file)})
        assert answer[0] == 200, answer
        assert not file.exists()
    assert ask(core, "POST", "/api/local/playlists", whole)[0] == 200
    return plan


def library(core):
    return ask(core, "GET", "/api/bootstrap")[1]


def test_everything_arrives_once(phone, tmp_path):
    whole = snapshot(song(1, liked=77), song(2), playlists=[("Večer", [2, 1])])
    assert copy(phone, tmp_path, whole) == {"songs": [2, 1], "covers": ["aa", "bb"]}
    here = library(phone)
    tracks = {t["videoId"]: t for t in here["library"]["tracks"]}
    first = tracks["video000001"]
    assert (first["title"], first["artist"], first["liked"], first["plays"], first["lastPlayed"], first["added"]) == ("Song 1", "AC/DC", 77, 2, 5000, 1001)
    assert first["cover"] and first["color"] != "#112233"
    assert [(a["title"], a["year"], a["ytId"]) for a in here["library"]["albums"]] == [("Album", 1980, "MPRE")]
    assert here["library"]["artists"][0]["image"] not in (None, first["cover"])
    assert [(p["name"], p["trackIds"]) for p in here["playlists"]] == [("Večer", [tracks["video000002"]["id"], first["id"]])]
    paths = ask(phone, "GET", "/api/local/paths")[1]
    assert paths[str(first["id"])].endswith("Song 1.mp3")
    assert copy(phone, tmp_path, whole) == {"songs": [], "covers": []}
    assert len(library(phone)["playlists"]) == 1


def test_news_from_the_computer(phone, tmp_path):
    copy(phone, tmp_path, snapshot(song(1, liked=77), playlists=[("A", [1])]))
    plan = copy(phone, tmp_path, snapshot(song(1), song(2), playlists=[("B", [1, 2])]))
    assert plan == {"songs": [2], "covers": []}
    here = library(phone)
    assert [t["liked"] for t in here["library"]["tracks"]] == [None, None]
    assert [(p["name"], len(p["trackIds"])) for p in here["playlists"]] == [("B", 2)]


def test_what_changed_on_the_phone_stays(phone, tmp_path):
    whole = snapshot(song(1), song(2), playlists=[("A", [1, 2])])
    copy(phone, tmp_path, whole)
    here = library(phone)
    playlist, gone = here["playlists"][0]["id"], here["library"]["tracks"][0]
    assert ask(phone, "PATCH", f"/api/playlists/{playlist}", {"name": "Mine"})[0] == 200
    assert ask(phone, "POST", "/api/tracks/delete", {"ids": [gone["id"]]})[0] == 200
    assert copy(phone, tmp_path, whole)["songs"] == []
    here = library(phone)
    assert [p["name"] for p in here["playlists"]] == ["Mine"] and len(here["library"]["tracks"]) == 1
    assert ask(phone, "DELETE", f"/api/playlists/{playlist}")[0] == 200
    copy(phone, tmp_path, whole)
    assert library(phone)["playlists"] == []
    assert len(copy(phone, tmp_path, whole, again=True)["songs"]) == 1  # asked for on purpose


def test_nonsense_is_refused(phone, tmp_path):
    assert ask(phone, "POST", "/api/local/plan", {"tracks": 5})[0] == 400
    assert ask(phone, "POST", "/api/local/song", {"track": song(1), "artists": [], "file": str(tmp_path / "no")})[0] == 404


def test_lyrics_come_along(phone):
    words = {"synced": True, "exact": True, "lines": [[1.0, "La la", 2.0, [[1.0, "La"], [1.5, "la"]]]], "source": "me", "more": 1}
    assert ask(phone, "POST", "/api/local/lyrics", {"videoId": "video000001", "lyrics": words})[0] == 200
    assert ask(phone, "POST", "/api/local/lyrics", {"videoId": "video000001", "lyrics": {**words, "source": "other"}})[0] == 200
    assert ask(phone, "POST", "/api/local/lyrics", {"videoId": "video000002", "lyrics": {"synced": False, "lines": []}})[0] == 200
    assert ask(phone, "GET", "/api/local/lyrics")[1] == ["video000001"]
    found = ask(phone, "GET", "/api/lyrics/video000001?title=x&artists=y&duration=9&words=1")[1]
    assert found["source"] == "me" and found["lines"] == words["lines"]


def test_listening_fetches_once(phone, monkeypatch, tmp_path):
    fetched, song = [], b"0123456789"

    def read(self, video_id, start, end):
        if video_id == "video000009":
            raise OnlineError("youtube", "No.")
        fetched.append((video_id, start))
        if len(fetched) == 2:
            raise OnlineError("youtube", "Later.", temporary=True)
        return streams.Piece(song[start : start + 4], start, len(song), "audio/mp4")

    monkeypatch.setattr(streams.Streams, "read", read)
    monkeypatch.setattr(handheld.time, "sleep", lambda _: None)
    monkeypatch.setattr(mp4, "join", lambda source, target: target.write_bytes(source.read_bytes()))
    for _ in range(2):
        status, answer = ask(phone, "POST", "/api/local/listen/video000001")
        assert status == 200 and Path(answer["file"]).read_bytes() == song
    assert fetched == [("video000001", 0), ("video000001", 4), ("video000001", 4), ("video000001", 8)]
    assert ask(phone, "POST", "/api/local/listen/video000009")[1]["message"] == "No."
    assert [f.name for f in (tmp_path / "phone/cache/listen").iterdir()] == ["video000001.m4a"]
