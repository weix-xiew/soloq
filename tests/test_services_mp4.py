"""Joining the fragments of YouTube's AAC files, checked with FFmpeg."""

from __future__ import annotations

import shutil
import subprocess

import pytest
from conftest import make_tone, picture
from mutagen.mp4 import MP4

from soloq.services import ffmpeg, mp4, tags


def run(*arguments: str) -> bytes:
    return subprocess.run([str(ffmpeg.find()), "-v", "error", *arguments], check=True, capture_output=True, timeout=60).stdout


def sound(path) -> bytes:
    return run("-i", str(path), "-map", "0:a", "-f", "md5", "-")


@pytest.fixture(scope="module", params=["0", "1"])
def fragmented(tmp_path_factory, request):  # with and without skipping the silence of the encoder
    folder = tmp_path_factory.mktemp("mp4")
    whole = make_tone(folder / "whole.m4a", 7)
    cut = folder / "cut.m4a"
    run("-i", str(whole), "-c", "copy", "-use_editlist", request.param, "-movflags", "+dash+global_sidx+empty_moov+default_base_moof",
        "-frag_duration", "2000000", str(cut))  # fmt: skip
    assert cut.read_bytes().count(b"moof") > 2
    return cut


def test_join_keeps_every_sound(fragmented, tmp_path):
    joined = tmp_path / "joined.m4a"
    mp4.join(fragmented, joined)
    data = joined.read_bytes()
    assert b"moof" not in data and b"mvex" not in data
    assert sound(joined) == sound(fragmented)
    assert MP4(joined).info.length == pytest.approx(7, abs=0.05)
    # Tags move the sound, so the index has to follow.
    tags.write(joined, title="Žltá", artists=["AC/DC", "B"], album="Al", track_no=3, year=1801, video_id="v", cover=picture((1, 2, 3), format="JPEG"))
    assert sound(joined) == sound(fragmented)
    assert MP4(joined)["\xa9ART"] == ["AC/DC, B"]
    tags.write(joined, title="B", artists=[], album=None, track_no=None, year=None, video_id="v", cover=None)
    assert "\xa9alb" not in MP4(joined) and "covr" in MP4(joined)


def test_damaged_files_are_refused(fragmented, tmp_path):
    for name, data in {"half": fragmented.read_bytes()[:-500], "text": b"hello, this is not music", "empty": b""}.items():
        path = tmp_path / name
        path.write_bytes(data)
        with pytest.raises(mp4.NotReadable):
            mp4.join(path, tmp_path / "out.m4a")
    whole = make_tone(tmp_path / "whole.m4a", 1)
    with pytest.raises(mp4.NotReadable):
        mp4.join(whole, tmp_path / "out.m4a")


def test_download_without_ffmpeg(app, fragmented, monkeypatch):
    from conftest import online, wait_for

    downloader = app.downloader
    downloader._convert = False
    downloader.tone = fragmented
    monkeypatch.setattr("soloq.services.ffmpeg.find", lambda: None)
    downloader.start()
    downloader.enqueue([online(1)])
    wait_for(lambda: app.db.one("SELECT 1 FROM tracks"))
    row = app.db.one("SELECT path, quality, duration FROM tracks")
    assert row["path"].endswith("Song 1.m4a") and row["quality"] == "m4a"
    assert row["duration"] == pytest.approx(7, abs=0.05)
    monkeypatch.undo()
    assert shutil.which("ffmpeg") is None or sound(row["path"]) == sound(fragmented)
