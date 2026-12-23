"""Covers, FFmpeg and tags."""

import io
import os
import threading
import time

import pytest
from conftest import make_tone, picture
from mutagen.id3 import ID3
from mutagen.mp3 import MP3, BitrateMode
from PIL import Image

from soloq.services import ffmpeg, tags
from soloq.services.covers import Covers, vivid_colour
from soloq.services.errors import OnlineError, Stopped


def size_of(path):
    with Image.open(path) as image:
        assert image.format == "JPEG"
        return image.size


# -- covers ----------------------------------------------------------------


def test_cover_is_cropped_to_the_middle(tmp_path):
    wide = Image.new("RGB", (1600, 900), (200, 30, 30))
    wide.paste((20, 60, 220), (350, 0, 1250, 900))
    data = io.BytesIO()
    wide.save(data, "PNG")
    covers = Covers(tmp_path)
    id, color = covers.save(data.getvalue())
    assert size_of(covers.path(id)) == (720, 720)
    assert size_of(covers.path(id, small=True)) == (160, 160)
    red, green, blue = Image.open(covers.path(id)).getpixel((5, 360))
    assert blue > 180 and red < 60, "the red edges are cut off"
    assert int(color[5:7], 16) > 180
    assert covers.save(data.getvalue()) == (id, color)
    assert len(list(tmp_path.iterdir())) == 2


def test_small_cover_is_not_blown_up(tmp_path):
    covers = Covers(tmp_path)
    id, _ = covers.save(picture((10, 120, 60), (200, 300)))
    assert size_of(covers.path(id)) == (200, 200)


def test_colour():
    mixed = Image.new("RGB", (100, 100), (240, 240, 240))
    mixed.paste((230, 40, 90), (0, 0, 100, 25))
    red, green, blue = (int(vivid_colour(mixed)[i : i + 2], 16) for i in (1, 3, 5))
    assert red > 200 and green < 90
    for grey in ((0, 0, 0), (128, 128, 128), (255, 255, 255), (120, 124, 122)):
        assert vivid_colour(Image.new("RGB", (50, 50), grey)) is None


@pytest.mark.parametrize("data", [b"", b"not an image", picture((1, 2, 3))[:60]])
def test_unreadable_image(tmp_path, data):
    with pytest.raises(OnlineError) as error:
        Covers(tmp_path).save(data)
    assert error.value.code == "invalid"
    assert not list(tmp_path.iterdir())


def test_transparent_and_palette_images(tmp_path):
    covers = Covers(tmp_path)
    for mode in ("RGBA", "P", "L", "CMYK"):
        data = io.BytesIO()
        Image.new(mode, (64, 64)).save(data, "TIFF" if mode == "CMYK" else "PNG")
        assert covers.path(covers.save(data.getvalue())[0])


def test_download_takes_the_first_that_works(tmp_path, monkeypatch):
    asked = []
    letterboxed = Image.new("RGB", (480, 360), (0, 0, 0))
    letterboxed.paste((250, 120, 10), (0, 45, 480, 315))
    data = io.BytesIO()
    letterboxed.save(data, "PNG")

    def get(self, url):
        asked.append(url)
        if "maxres" in url:
            raise OSError("404")
        return b"broken" if "broken" in url else data.getvalue()

    monkeypatch.setattr(Covers, "_get", get)
    covers = Covers(tmp_path)
    urls = ["https://i.ytimg.com/maxres", "https://i.ytimg.com/broken", "https://i.ytimg.com/hq"]
    id, color = covers.download(urls)
    assert asked == urls
    assert size_of(covers.path(id)) == (270, 270), "the black bars are gone"
    assert covers.download(urls[2:]) == (id, color)
    assert len(asked) == 3, "remembered"
    assert covers.download(["https://i.ytimg.com/broken"]) is None


def test_download_only_from_youtube(tmp_path, monkeypatch):
    monkeypatch.setattr("soloq.services.covers.requests.get", lambda *a, **k: pytest.fail("must not be asked"))
    covers = Covers(tmp_path)
    assert covers.download(["https://example.org/a.jpg", "http://i.ytimg.com/a.jpg", "https://127.0.0.1/x", ""]) is None


def test_path_accepts_only_ids(tmp_path):
    (tmp_path / "secret.jpg").write_bytes(b"x")
    covers = Covers(tmp_path / "covers")
    assert covers.path("../secret") is None
    assert covers.path("0" * 16) is None


def test_prune(tmp_path):
    covers = Covers(tmp_path)
    kept, _ = covers.save(picture((200, 0, 0)))
    old, _ = covers.save(picture((0, 200, 0)))
    fresh, _ = covers.save(picture((0, 0, 200)))
    for id in (kept, old):
        for small in (False, True):
            os.utime(covers.path(id, small), (1, 1))
    assert covers.prune({kept}) == 1
    assert covers.path(kept) and covers.path(fresh) and not covers.path(old)


# -- ffmpeg and tags -------------------------------------------------------


@pytest.mark.parametrize(("quality", "bitrate"), [("320", 320), ("256", 256), ("192", 192), ("128", 128), ("v0", None)])
def test_conversion(tmp_path, tone, quality, bitrate):
    target = tmp_path / "out.mp3"
    progress = []
    ffmpeg.to_mp3(tone, target, quality, 2.0, progress.append, lambda: False)
    info = MP3(target).info
    assert info.sample_rate == 48000
    assert info.length == pytest.approx(2, abs=0.1)
    assert progress[-1] == 1.0 and progress == sorted(progress)
    if bitrate:
        assert info.bitrate == bitrate * 1000
    else:
        assert info.bitrate_mode == BitrateMode.VBR


def test_conversion_can_be_stopped(tmp_path):
    source = make_tone(tmp_path / "long.webm", 1200)
    target = tmp_path / "out.mp3"
    stop = threading.Event()
    progress = []

    def on_progress(part):
        progress.append(part)
        if part > 0:
            stop.set()

    started = time.monotonic()
    with pytest.raises(Stopped):
        ffmpeg.to_mp3(source, target, "320", 1200, on_progress, stop.is_set)
    assert time.monotonic() - started < 5
    assert 0 < progress[-1] < 1
    assert not target.exists()


def test_conversion_failure_is_reported(tmp_path):
    broken = tmp_path / "broken.webm"
    broken.write_bytes(b"nothing useful")
    with pytest.raises(ffmpeg.FFmpegError):
        ffmpeg.to_mp3(broken, tmp_path / "out.mp3", "320", None, lambda part: None, lambda: False)
    assert not (tmp_path / "out.mp3").exists()


def test_tags(tmp_path, tone):
    file = tmp_path / "out.mp3"
    ffmpeg.to_mp3(tone, file, "128", 2, lambda part: None, lambda: False)
    cover = picture((200, 10, 10), format="JPEG")
    names = {"title": "Žltá ruža", "artists": ["AC/DC", "Věra"], "video_id": "NPdgPZ0u3zQ"}
    tags.write(file, **names, album="Album", track_no=7, year=2019, cover=cover)
    saved = ID3(file, translate=False)
    assert saved.version == (2, 3, 0)
    assert saved["TIT2"].text == ["Žltá ruža"]
    assert str(saved["TPE1"]) == "AC/DC, Věra"
    assert [str(saved[f]) for f in ("TPE2", "TALB", "TRCK", "TYER")] == ["AC/DC", "Album", "7", "2019"]
    assert saved["WOAS"].url.endswith("NPdgPZ0u3zQ")
    assert saved.getall("APIC")[0].data == cover

    tags.write(file, title="New", artists=["B"], album=None, track_no=None, year=None, video_id="x" * 11, cover=None)
    saved = ID3(file, translate=False)
    assert str(saved["TIT2"]) == "New" and "TALB" not in saved and "TRCK" not in saved
    assert saved.getall("APIC")[0].data == cover, "the picture stays"
    assert MP3(file).info.length == pytest.approx(2, abs=0.1)


def test_ffmpeg_from_the_environment(tmp_path, monkeypatch):
    program = tmp_path / "ffmpeg.exe"
    program.write_bytes(b"")
    monkeypatch.setattr(ffmpeg, "_found", None)
    monkeypatch.setenv("SOLOQ_FFMPEG", str(program))
    assert ffmpeg.find() == program
