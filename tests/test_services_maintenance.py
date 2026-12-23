import errno
import os

import pytest
from conftest import online, picture, wait_for

from soloq.data.settings import InvalidSetting
from soloq.services import files
from soloq.services.maintenance import Maintenance


@pytest.fixture
def upkeep(app):
    return Maintenance(app.library, app.settings, app.covers, app.events, app.downloader)


def add(app, number, cover=None):
    folder = app.music / f"Artist {number}"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"Song {number}.mp3"
    file.write_bytes(b"x" * 100)
    return app.library.add(online(number), path=file, size=100, quality="320", cover=cover, color=None)


def test_missing_files(app, upkeep):
    first, second = add(app, 1), add(app, 2)
    app.library.path(first).unlink()
    upkeep.check_files()
    [event] = wait_for(lambda: app.events.of("library"))
    assert [(t["id"], t["missing"]) for t in event["tracks"]] == [(first, True)]
    app.library.path(first).write_bytes(b"back")
    upkeep.check_files()
    wait_for(lambda: len(app.events.of("library")) == 2)
    assert not any(t["missing"] for t in app.library.tracks([first, second]))


def moved(app):
    return wait_for(lambda: next((m for m in app.events.of("library.move") if m["finished"]), None))


def test_move(app, upkeep, tmp_path):
    ids = [add(app, n) for n in range(1, 6)]
    target = tmp_path / "elsewhere" / "Music"
    upkeep.move_library(str(target))
    assert moved(app) == {"done": 5, "total": 5, "failed": 0, "finished": True}
    assert app.settings["music_dir"] == str(target)
    assert app.events.of("settings")[-1]["music_dir"] == str(target)
    for number, id in enumerate(ids, 1):
        assert app.library.path(id) == target / f"Artist {number}" / f"Song {number}.mp3"
        assert app.library.path(id).is_file()
    assert not any(app.music.rglob("*")), "nothing is left behind"


@pytest.mark.parametrize("name", ["music/inner", "."])
def test_move_into_a_nested_folder(app, upkeep, tmp_path, name):
    id = add(app, 1)
    target = tmp_path / name
    upkeep.move_library(str(target))
    assert moved(app)["done"] == 1
    assert app.library.path(id) == target / "Artist 1" / "Song 1.mp3" and app.library.path(id).is_file()


def test_move_while_playing_and_with_a_taken_name(app, upkeep, tmp_path):
    playing, taken = add(app, 1), add(app, 2)
    target = tmp_path / "new"
    (target / "Artist 2").mkdir(parents=True)
    (target / "Artist 2" / "Song 2.mp3").write_bytes(b"mine")
    old = app.library.path(playing)
    with old.open("rb"):
        upkeep.move_library(str(target))
        assert moved(app)["failed"] == 0
        assert app.library.path(playing).read_bytes() == b"x" * 100
    assert app.library.path(taken).name == "Song 2 (2).mp3"
    assert (target / "Artist 2" / "Song 2.mp3").read_bytes() == b"mine"
    wait_for(lambda: not old.exists())


def test_move_to_an_unusable_folder(app, upkeep):
    with pytest.raises(InvalidSetting):
        upkeep.move_library("relative")
    upkeep.move_library(app.settings["music_dir"])  # the refused move left nothing locked
    assert moved(app)["total"] == 0


def test_delete(app, upkeep):
    cover, _ = app.covers.save(picture((250, 0, 0)))
    for small in (False, True):
        os.utime(app.covers.path(cover, small), (1, 1))
    first, second = add(app, 1, cover), add(app, 2)
    path = app.library.path(first)
    with path.open("rb"):
        upkeep.delete_tracks([first])
        assert app.events.of("library.removed") == [{"ids": [first]}]
        assert [t["id"] for t in app.library.tracks()] == [second]
    wait_for(lambda: not path.parent.exists())
    assert app.library.path(second).is_file()
    wait_for(lambda: app.covers.path(cover) is None)


def test_place_across_drives(tmp_path, monkeypatch):
    """Renaming to another drive fails, so the file is copied under a temporary name first."""
    source = tmp_path / "a" / "song.mp3"
    source.parent.mkdir()
    source.write_bytes(b"music")
    rename = os.rename

    def one_drive_only(old, new):
        if old == source:
            raise OSError(errno.EXDEV, "not the same device")
        rename(old, new)

    monkeypatch.setattr(files.os, "rename", one_drive_only)
    assert files.place(source, tmp_path / "b", "Song") == tmp_path / "b" / "Song.mp3"
    assert not source.exists() and [p.name for p in (tmp_path / "b").iterdir()] == ["Song.mp3"]
