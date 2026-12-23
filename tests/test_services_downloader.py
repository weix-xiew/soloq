import threading
import time
from pathlib import Path

import pytest
from conftest import online, video, wait_for
from mutagen.id3 import ID3
from mutagen.mp3 import MP3

from soloq.services.errors import OnlineError, limited, offline


def jobs(app, downloader=None):
    return (downloader or app.downloader).snapshot()["jobs"]


def job_of(app, number, downloader=None):
    return next((j for j in jobs(app, downloader) if j["videoId"] == video(number)), None)


def wait_status(app, number, status, downloader=None):
    return wait_for(lambda: (j := job_of(app, number, downloader)) and j["status"] == status and j)


def gate(app, *numbers, deaf=False):
    for number in numbers:
        app.downloader.gates[video(number)] = threading.Event()
        if deaf:
            app.downloader.deaf.add(video(number))
    return [app.downloader.gates[video(number)] for number in numbers]


def idle(app):
    return wait_for(lambda: not app.downloader._runs)


def library_files(app):
    return sorted(p.relative_to(app.music).as_posix() for p in app.music.rglob("*") if p.is_file())


def test_download(app):
    app.downloader.start()
    assert app.downloader.enqueue([online(1)]) == {"queued": 1, "duplicates": []}
    job = wait_status(app, 1, "done")
    idle(app)
    [track] = app.library.tracks()
    assert job["trackId"] == track["id"] and job["progress"] == 1 and job["error"] is None
    assert track["title"] == "Song 1" and track["quality"] == "128" and track["trackNo"] == 1
    assert track["duration"] == pytest.approx(2, abs=0.1) and track["color"]
    file = app.library.path(track["id"])
    assert file == app.music / "Artist 1" / "Song 1.mp3"
    assert track["size"] == file.stat().st_size and MP3(file).info.bitrate == 128000
    saved = ID3(file)
    assert str(saved["TIT2"]) == "Song 1" and saved.getall("APIC")
    wait_for(lambda: not list(app.paths.temp.iterdir()))

    statuses = [j["status"] for j in app.events.of("download")]
    assert list(dict.fromkeys(statuses)) == ["resolving", "downloading", "converting", "done"]
    progress = [j["progress"] for j in app.events.of("download")]
    assert progress == sorted(progress)
    first, *later = app.events.of("library")
    assert first["tracks"][0]["id"] == track["id"] and first["albums"][0]["title"] == "Album 1"
    assert later[0]["artists"][0]["image"], "the artist picture follows"
    row = app.db.one("SELECT status, track_id FROM downloads")
    assert (row["status"], row["track_id"]) == ("done", track["id"])


def test_metadata_is_completed(app):
    app.yt.tracks[video(1)] = online(1, title="Real title", trackNo=None, year=None)
    app.yt.albums["MPREb_1"] = {"tracks": [online(1, title="Real title", trackNo=9)], "year": 1999, "thumb": None}
    app.downloader.start()
    app.downloader.enqueue([{"videoId": video(1), "title": "Artist 1 - Real title (Official Video)"}])
    wait_status(app, 1, "done")
    [track] = app.library.tracks()
    assert (track["title"], track["artist"], track["trackNo"]) == ("Real title", "Artist 1", 9)
    assert app.library.bundle([track["id"]])["albums"][0]["year"] == 1999


def test_unknown_to_youtube_music_still_downloads(app):
    app.downloader.start()
    app.downloader.enqueue([online(1, album=None, artists=[{"name": "Somebody", "id": None}])])
    wait_status(app, 1, "done")
    assert app.library.tracks()[0]["albumId"] is None


def test_same_file_name_is_not_overwritten(app):
    app.downloader.start()
    app.downloader.enqueue([online(1, title="Same", artists=[{"name": "A", "id": None}], duration=100)])
    wait_status(app, 1, "done")
    app.downloader.enqueue([online(2, title="Same?", artists=[{"name": "A", "id": None}], duration=300)], force=True)
    wait_status(app, 2, "done")
    assert library_files(app) == ["A/Same (2).mp3", "A/Same.mp3"]


def test_duplicates_and_force(app):
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    done = wait_status(app, 1, "done")
    similar = online(2, title="Song 1 (Official Video)", artists=online(1)["artists"], duration=4)
    result = app.downloader.enqueue([online(1), similar])
    assert result == {
        "queued": 0,
        "duplicates": [
            {"videoId": video(1), "trackId": done["trackId"], "reason": "same"},
            {"videoId": video(2), "trackId": done["trackId"], "reason": "similar"},
        ],
    }
    assert app.downloader.enqueue([online(1), similar], force=True)["queued"] == 1
    wait_status(app, 2, "done")
    assert len(app.library.tracks()) == 2


def test_duplicates_within_the_queue(app):
    twin = online(2, title="Song 1", artists=online(1)["artists"], duration=5)
    result = app.downloader.enqueue([online(1), online(1), twin, online(3)])
    assert result["queued"] == 2
    assert [(d["videoId"], d["trackId"], d["reason"]) for d in result["duplicates"]] == [
        (video(1), None, "same"), (video(2), None, "similar"),
    ]  # fmt: skip


def test_duplicate_found_after_resolving(app):
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    done = wait_status(app, 1, "done")
    app.yt.tracks[video(2)] = online(2, title="Song 1", artists=online(1)["artists"], album=online(1)["album"])
    app.downloader.enqueue([{"videoId": video(2), "title": "some upload"}])
    job = wait_status(app, 2, "duplicate")
    assert job["trackId"] == done["trackId"]
    assert video(2) not in app.downloader.fetches
    app.downloader.force(job["id"])
    wait_status(app, 2, "done")


def test_pause_and_resume(app):
    [door] = gate(app, 1)
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    id = wait_status(app, 1, "downloading")["id"]
    wait_for(lambda: app.downloader.fetches)
    app.downloader.pause(id)
    job = job_of(app, 1)
    assert job["status"] == "paused" and job["speed"] is None and app.downloader.snapshot()["paused"]
    idle(app)
    assert (app.paths.temp / str(id)).is_dir(), "partial files are kept"
    assert job_of(app, 1)["status"] == "paused"
    door.set()
    app.downloader.resume(id)
    wait_status(app, 1, "done")
    assert app.downloader.fetches == [video(1)] * 2


def test_resume_while_the_worker_is_still_leaving(app):
    [door] = gate(app, 1, deaf=True)
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    id = wait_status(app, 1, "downloading")["id"]
    wait_for(lambda: app.downloader.fetches)
    for _ in range(3):
        app.downloader.pause(id)
        app.downloader.resume(id)
    app.downloader.pause_all()
    app.downloader.resume_all()
    assert job_of(app, 1)["status"] == "queued" and len(app.downloader._runs) == 1
    door.set()
    wait_status(app, 1, "done")
    idle(app)
    assert app.downloader.overlaps == 0 and len(app.library.tracks()) == 1


def test_interrupted_conversion_does_not_download_again(app, monkeypatch):
    from soloq.services import downloader as module

    convert, reached = module.ffmpeg.to_mp3, threading.Event()

    def slow(source, target, quality, duration, on_progress, should_stop):
        reached.set()
        wait_for(should_stop)
        convert(source, target, quality, duration, on_progress, should_stop)

    monkeypatch.setattr(module.ffmpeg, "to_mp3", slow)
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    assert reached.wait(5)
    app.downloader.pause(job_of(app, 1)["id"])
    idle(app)
    monkeypatch.setattr(module.ffmpeg, "to_mp3", convert)
    app.downloader.resume(job_of(app, 1)["id"])
    wait_status(app, 1, "done")
    assert app.downloader.fetches == [video(1)]


def test_cancel_and_add_again(app):
    [door] = gate(app, 1, deaf=True)
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    first = wait_status(app, 1, "downloading")["id"]
    wait_for(lambda: app.downloader.fetches)
    app.downloader.cancel(first)
    assert jobs(app) == [] and app.db.all("SELECT * FROM downloads") == []
    assert app.downloader.enqueue([online(1)])["queued"] == 1
    assert job_of(app, 1)["id"] != first
    door.set()
    wait_status(app, 1, "done")
    idle(app)
    assert library_files(app) == ["Artist 1/Song 1.mp3"]
    wait_for(lambda: not list(app.paths.temp.iterdir()))


def test_cancel_while_resolving(app):
    entered, leave = threading.Event(), threading.Event()

    def track(id):
        entered.set()
        leave.wait(5)
        return online(1)

    app.yt.track = track
    app.downloader.start()
    app.downloader.enqueue([online(1, album=None)])
    assert entered.wait(5)
    app.downloader.cancel(job_of(app, 1)["id"])
    leave.set()
    idle(app)
    assert jobs(app) == [] and app.library.tracks() == [] and app.downloader.fetches == []


def test_pause_and_cancel_come_too_late(app, monkeypatch):
    """Once the song is being added to the library the job simply finishes."""
    from soloq.services import downloader as module

    place = module.files.place

    def interfere(*args):
        id = job_of(app, 1)["id"]
        app.downloader.pause(id)
        app.downloader.cancel(id)
        app.downloader.pause_all()
        return place(*args)

    monkeypatch.setattr(module.files, "place", interfere)
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    wait_status(app, 1, "done")
    assert len(app.library.tracks()) == 1


def test_failure_and_retry(app):
    app.downloader.failures[video(1)] = [OnlineError("youtube", "This is private.")]
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    job = wait_status(app, 1, "failed")
    assert job["error"] == "This is private." and app.downloader.fetches == [video(1)]
    app.downloader.retry(job["id"])
    assert wait_status(app, 1, "done")["error"] is None


def test_network_errors_are_retried_twice(app):
    app.downloader.failures[video(1)] = [offline(), offline()]
    app.downloader.failures[video(2)] = [offline()] * 3
    app.downloader.start()
    app.downloader.enqueue([online(1), online(2)])
    wait_status(app, 1, "done")
    assert "internet" in wait_status(app, 2, "failed")["error"]
    assert app.downloader.fetches.count(video(1)) == app.downloader.fetches.count(video(2)) == 3


def test_unexpected_error_does_not_stop_the_queue(app):
    app.downloader.failures[video(1)] = [RuntimeError("boom")]
    app.downloader.start()
    app.downloader.enqueue([online(1), online(2)])
    assert "boom" not in wait_status(app, 1, "failed")["error"]
    wait_status(app, 2, "done")


def test_queue_pauses_when_youtube_refuses_everything(app):
    app.settings.update({"parallel_downloads": 1})
    app.downloader.failures = {video(n): [limited()] for n in range(1, 11)}
    app.downloader.start()
    app.downloader.enqueue([online(n) for n in range(1, 11)])
    wait_for(lambda: app.downloader.snapshot()["paused"])
    idle(app)
    assert [j["status"] for j in jobs(app)] == ["failed"] * 3 + ["paused"] * 7
    app.downloader.failures.clear()
    app.downloader.resume_all()
    wait_for(lambda: [j["status"] for j in jobs(app)] == ["failed"] * 3 + ["done"] * 7)


def test_adding_a_failed_song_again_replaces_the_job(app):
    playlist = app.playlists.create("Import")
    app.downloader.failures[video(1)] = [OnlineError("youtube", "No.")]
    app.downloader.start()
    app.downloader.enqueue([online(1)], playlist)
    wait_status(app, 1, "failed")
    idle(app)
    assert app.downloader.enqueue([online(1)])["queued"] == 1
    wait_status(app, 1, "done")
    assert len(jobs(app)) == 1
    wait_for(lambda: len(app.playlists.get(playlist)["trackIds"]) == 1)


def test_a_song_stays_done_when_its_artist_picture_fails(app, monkeypatch):
    monkeypatch.setattr(app.yt, "artist_image", lambda id: 1 / 0)
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    wait_status(app, 1, "done")
    idle(app)
    assert job_of(app, 1)["status"] == "done"


def test_restart(app):
    gate(app, 1)
    app.downloader.start()
    app.downloader.enqueue([online(1), online(2), online(3)])
    app.downloader.pause(job_of(app, 3)["id"])
    wait_status(app, 1, "downloading")
    wait_status(app, 2, "done")
    wait_for(lambda: video(1) in app.downloader.fetches)
    started = time.monotonic()
    app.downloader.stop()
    assert time.monotonic() - started < 2.5
    (app.paths.temp / "999").mkdir()
    (app.paths.temp / "999" / "old.part").write_bytes(b"x")
    keep = app.paths.temp / str(job_of(app, 1)["id"])
    assert keep.is_dir()

    second = app.new_downloader()
    assert [j["status"] for j in jobs(app, second)] == ["queued", "done", "paused"]
    second.start()
    assert not (app.paths.temp / "999").exists()
    wait_status(app, 1, "done", second)
    assert job_of(app, 3, second)["status"] == "paused"
    second.enqueue([online(4)])
    assert job_of(app, 4, second)["id"] > job_of(app, 3, second)["id"]


def test_stop_does_not_wait_for_a_stuck_worker(app):
    [door] = gate(app, 1, deaf=True)
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    wait_for(lambda: app.downloader.fetches)
    started = time.monotonic()
    app.downloader.stop()
    assert time.monotonic() - started < 2.5
    assert app.db.one("SELECT status FROM downloads")["status"] == "queued"
    door.set()
    idle(app)
    assert app.library.tracks() == []


def test_playlist_keeps_its_order(app):
    app.settings.update({"parallel_downloads": 4})
    app.downloader.start()
    app.downloader.enqueue([online(3)])
    wait_status(app, 3, "done")
    doors = gate(app, 1, 2)
    playlist = app.playlists.create("Import", "PL1")
    app.downloader.enqueue([online(n) for n in (1, 2, 3, 4, 5)], playlist)
    present = {t["videoId"]: t["id"] for t in app.library.tracks()}
    assert app.playlists.get(playlist)["trackIds"][0] == present[video(3)], "what was here already is there at once"
    wait_status(app, 5, "done")
    doors[1].set()
    wait_status(app, 2, "done")
    doors[0].set()
    wait_status(app, 1, "done")
    idle(app)
    present = {t["videoId"]: t["id"] for t in app.library.tracks()}
    assert app.playlists.get(playlist)["trackIds"] == [present[video(n)] for n in (1, 2, 3, 4, 5)]
    assert app.events.of("playlist")[-1]["trackIds"] == app.playlists.get(playlist)["trackIds"]


def test_song_wanted_by_two_playlists(app):
    first, second, deleted = (app.playlists.create(name) for name in "ABC")
    app.downloader.enqueue([online(1), online(2)], first)
    assert app.downloader.enqueue([online(2), online(3)], second)["queued"] == 1
    app.downloader.enqueue([online(3)], deleted)
    app.playlists.delete(deleted)
    app.downloader.start()
    for number in (1, 2, 3):
        wait_status(app, number, "done")
    ids = {t["videoId"]: t["id"] for t in app.library.tracks()}
    assert app.playlists.get(first)["trackIds"] == [ids[video(1)], ids[video(2)]]
    assert app.playlists.get(second)["trackIds"] == [ids[video(2)], ids[video(3)]]


def test_missing_file_is_downloaded_again(app):
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    id = wait_status(app, 1, "done")["trackId"]
    idle(app)
    app.library.edit(id, "My title", ["My artist"], "My album")
    app.library.set_liked([id], True)
    Path(app.library.path(id)).unlink()
    app.library.set_missing([(id, True)])
    app.downloader.enqueue([online(1)], force=True)
    wait_for(lambda: not app.library.tracks()[0]["missing"])
    idle(app)
    [track] = app.library.tracks()
    assert (track["id"], track["title"], track["artist"]) == (id, "My title", "My artist") and track["liked"]
    assert str(ID3(app.library.path(id))["TIT2"]) == "My title"
    assert [a["title"] for a in app.library.snapshot()["albums"] if a["id"] == track["albumId"]] == ["My album"]


def test_thousand_songs(app):
    tracks = [online(n) for n in range(1, 1001)]
    started = time.monotonic()
    assert app.downloader.enqueue(tracks)["queued"] == 1000
    app.downloader.pause_all()
    app.downloader.resume_all()
    assert app.downloader.enqueue(tracks)["queued"] == 0
    app.downloader.cancel(job_of(app, 500)["id"])
    assert time.monotonic() - started < 2
    assert len(app.events.of("downloads")) == 4 and app.events.of("download") == []

    app.settings.update({"parallel_downloads": 3})
    app.downloader.start()
    wait_for(lambda: len(app.library.tracks()) >= 5)
    started = time.monotonic()
    app.downloader.pause_all()
    app.downloader.snapshot()
    assert time.monotonic() - started < 0.5
    idle(app)
    assert app.downloader.most_busy == 3 and app.downloader.overlaps == 0


def test_more_workers_when_the_setting_changes(app):
    doors = gate(app, 1, 2, 3)
    app.settings.update({"parallel_downloads": 1})
    app.downloader.start()
    app.downloader.enqueue([online(n) for n in (1, 2, 3)])
    wait_status(app, 1, "downloading")
    assert job_of(app, 2)["status"] == "queued"
    app.settings.update({"parallel_downloads": 3})
    app.downloader.wake()
    wait_status(app, 3, "downloading")
    for door in doors:
        door.set()
    wait_status(app, 3, "done")


def test_clear_finished(app):
    app.downloader.failures[video(2)] = [OnlineError("youtube", "No.")]
    app.downloader.start()
    app.downloader.enqueue([online(1), online(2)])
    wait_status(app, 1, "done")
    wait_status(app, 2, "failed")
    app.downloader.clear_finished()
    assert [j["videoId"] for j in jobs(app)] == [video(2)]
    assert app.db.one("SELECT COUNT(*) AS n FROM downloads")["n"] == 1


def test_actions_on_unknown_or_unsuitable_jobs_do_nothing(app):
    app.downloader.enqueue([online(1)])
    for action in ("pause", "resume", "retry", "force", "cancel"):
        getattr(app.downloader, action)(12345)
    id = job_of(app, 1)["id"]
    for action in ("resume", "retry", "force"):
        getattr(app.downloader, action)(id)
    assert job_of(app, 1)["status"] == "queued"
