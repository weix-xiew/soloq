"""New versions of the app, against a small GitHub on this computer; installing them; FFmpeg."""

from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from soloq.core.staged import ATTEMPTS, PARTS, Note, Staged, number
from soloq.services import app_update, fetch, ffmpeg, programs
from soloq.services import tools as tools_module
from soloq.services.app_update import AppUpdate
from soloq.services.errors import OnlineError
from soloq.services.tools import Tools
from soloq.services.updater import PyPI

NEW = "99.1.0"
FILES = {"SoloQ/SoloQ.exe": b"new exe", "SoloQ/SoloQ.exe.config": b"<configuration/>", "SoloQ/_internal/lib/a.dll": b"new dll"}


def zipped(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, content in files.items():
            entry = zipfile.ZipInfo("placeholder")
            entry.filename = name
            archive.writestr(entry, content)
    return data.getvalue()


class Events:
    def __init__(self):
        self.sent = []

    def publish(self, kind, data=None):
        self.sent.append((kind, data))


@pytest.fixture
def github(monkeypatch):
    """`pages` maps paths to (status, body); `asked` lists what was requested."""
    pages, asked = {}, []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append((self.path, dict(self.headers)))
            status, body = pages.get(self.path, (404, b"{}"))
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setenv("SOLOQ_UPDATE_API", base)
    monkeypatch.setattr(app_update, "REPOSITORY", "")

    def publish(version=NEW, files=FILES, digest="right", data=None):
        data = zipped(files) if data is None else data
        name = f"SoloQ-{version}-win64.zip"
        right = hashlib.sha256(data).hexdigest()
        asset = {"name": name, "size": len(data), "browser_download_url": f"{base}/{name}"}
        assets = [asset]
        if digest == "beside":
            assets.append({"name": f"{name}.sha256", "browser_download_url": f"{base}/{name}.sha256"})
            pages[f"/{name}.sha256"] = (200, f"{right} *{name}\n".encode())
        elif digest:
            asset["digest"] = f"sha256:{right if digest == 'right' else '0' * 64}"
        pages[f"/{name}"] = (200, data)
        pages["/repos/owner/soloq/releases/latest"] = (200, json.dumps({"tag_name": f"v{version}", "assets": assets}).encode())
        return asset

    yield SimpleNamespace(pages=pages, asked=asked, publish=publish, base=base)
    server.shutdown()
    server.server_close()


@pytest.fixture
def home(tmp_path):
    """The installed app: old files, and something that belongs to the user."""
    app = tmp_path / "app"
    (app / "_internal" / "lib").mkdir(parents=True)
    (app / "_internal" / "lib" / "a.dll").write_bytes(b"old dll")
    (app / "_internal" / "gone.dll").write_bytes(b"old dll")
    (app / "SoloQ.exe").write_bytes(b"old exe")
    (app / "notes.txt").write_text("mine")
    return SimpleNamespace(app=app, update=tmp_path / "data" / "update", staged=Staged(tmp_path / "data" / "update"))


@pytest.fixture
def make(home):
    def build(auto=True):
        return AppUpdate(home.update, {"auto_update": auto}, Events(), home.app)

    return build


def wait(condition, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("Nothing happened in time")


def state(subject):
    return subject.status()["state"]


# -- finding and downloading -------------------------------------------------


def test_without_a_repository_or_from_source_nothing_happens(home, monkeypatch, github):
    assert AppUpdate(home.update, {"auto_update": True}, Events()).status()["state"] == "unsupported", "not packaged"
    monkeypatch.delenv("SOLOQ_UPDATE_API")
    subject = AppUpdate(home.update, {"auto_update": True}, Events(), home.app)
    subject.start()
    assert state(subject) == "unsupported"
    with pytest.raises(OnlineError):
        subject.check()
    assert github.asked == []


@pytest.mark.parametrize("address", ["https://example.org", "http://127.0.0.1.example.org:80", "http://localhost:80", "http://127.0.0.1:80/x"])
def test_the_address_for_tests_stays_on_this_computer(monkeypatch, address):
    monkeypatch.setenv("SOLOQ_UPDATE_API", address)
    assert app_update.source()[0] == "https://api.github.com"


@pytest.mark.parametrize("digest", ["right", "beside"])
def test_a_newer_version_is_downloaded_and_waits(github, make, home, digest):
    github.publish(digest=digest)
    subject = make()
    subject.check()
    wait(lambda: state(subject) == "ready")
    assert subject.status()["latest"] == NEW and subject.status()["blocked"] is None
    assert (home.staged.files(NEW) / "_internal" / "lib" / "a.dll").read_bytes() == b"new dll"
    assert sorted(entry.name for entry in home.update.iterdir()) == [NEW, "staged.json"]
    assert home.staged.installable("1.0.0").version == NEW
    assert (home.app / "SoloQ.exe").read_bytes() == b"old exe", "nothing is replaced yet"
    assert [data["state"] for kind, data in subject._events.sent if kind == "update"][-1] == "ready"
    for _, headers in github.asked:
        assert headers["User-Agent"] == "SoloQ"
    downloads = len(github.asked)
    subject.check()
    assert state(subject) == "ready" and len(github.asked) == downloads + 1, "not downloaded twice"
    assert state(make()) == "ready", "still known after a restart"


def test_manual_updates_ask_first(github, make):
    github.publish()
    subject = make(auto=False)
    assert subject.check()["state"] == "available" and len(github.asked) == 1
    subject.download()
    wait(lambda: state(subject) == "ready")


@pytest.mark.parametrize("version", ["1.0.0", "0.9.9", "1.0"])
def test_nothing_newer(github, make, monkeypatch, version):
    monkeypatch.setattr(app_update, "__version__", "1.0.0")
    github.publish(version)
    assert make().check()["state"] == "idle" and len(github.asked) == 1


@pytest.mark.parametrize("tag", ["nightly", "", None, "1.x", "../../evil"])
def test_strange_versions_are_refused(github, make, home, tag):
    github.pages["/repos/owner/soloq/releases/latest"] = (200, json.dumps({"tag_name": tag, "assets": []}).encode())
    with pytest.raises(OnlineError):
        make().check()
    assert not home.update.exists()


@pytest.mark.parametrize("page, code", [((404, b"{}"), "not_found"), ((403, b"{}"), "youtube"), ((200, b"<html>"), "youtube"), ((200, b"[]"), "youtube")])
def test_github_answers_something_else(github, make, page, code):
    github.pages["/repos/owner/soloq/releases/latest"] = page
    subject = make()
    with pytest.raises(OnlineError) as error:
        subject.check()
    assert error.value.code == code and state(subject) == "idle"


BROKEN = {
    "wrong digest": {"digest": "wrong"},
    "no digest": {"digest": None},
    "not a zip": {"data": b"not a zip"},
    "outside": {"files": {**FILES, "SoloQ/../../evil.txt": b"evil"}},
    "absolute": {"files": {**FILES, "C:/evil.txt": b"evil"}},
    "other top folder": {"files": {**FILES, "Other/x": b""}},
    "incomplete": {"files": {"SoloQ/SoloQ.exe": b"new exe"}},
}


@pytest.mark.parametrize("case", BROKEN)
def test_broken_releases_are_refused(github, make, home, tmp_path, case):
    github.publish(**BROKEN[case])
    subject = make()
    subject.check()
    wait(lambda: state(subject) == "error")
    assert subject.status()["error"]
    assert not home.staged.installable("1.0.0") and not list(home.update.glob("*"))
    assert not list(tmp_path.rglob("evil*"))
    github.publish()
    subject.check()
    wait(lambda: state(subject) == "ready")


def test_a_release_without_a_windows_file(github, make):
    github.publish()
    page = json.loads(github.pages["/repos/owner/soloq/releases/latest"][1])
    page["assets"] = [{"name": "Source.zip"}]
    github.pages["/repos/owner/soloq/releases/latest"] = (200, json.dumps(page).encode())
    subject = make()
    subject.check()
    wait(lambda: state(subject) == "error")


def test_downloads_only_come_from_the_release(make, monkeypatch):
    monkeypatch.delenv("SOLOQ_UPDATE_API", raising=False)
    monkeypatch.setattr(app_update, "REPOSITORY", "Me/SoloQ")
    subject = make()
    good = "https://github.com/me/soloq/releases/download/v9/SoloQ.zip"
    assert subject._address({"browser_download_url": good}) == good
    for url in ("https://github.com/other/soloq/releases/download/v9/x", "http://github.com/me/soloq/releases/download/v9/x",
                "https://github.com.evil.org/me/soloq/releases/download/v9/x", "http://127.0.0.1:1/x", ""):  # fmt: skip
        with pytest.raises(OnlineError):
            subject._address({"browser_download_url": url})


def test_a_folder_that_cannot_be_changed(github, make, monkeypatch):
    monkeypatch.setattr(app_update, "writable", lambda folder: False)
    github.publish()
    subject = make()
    status = subject.check()
    assert status["state"] == "available" and "Move the whole SoloQ folder" in status["blocked"]
    assert len(github.asked) == 1, "a download would be pointless"


def test_the_background_check(github, make, monkeypatch):
    monkeypatch.setattr(app_update, "_FIRST_CHECK", 0.01)
    monkeypatch.setattr(app_update, "_CHECK_EVERY", 0.05)
    off = make(auto=False)
    off.start()
    time.sleep(0.2)
    off.stop()
    assert github.asked == [], "switched off"
    subject = make()
    subject.start()
    wait(lambda: len(github.asked) > 1)
    assert subject.status()["error"] is None and state(subject) in ("idle", "checking"), "quiet while GitHub has nothing"
    github.publish()
    wait(lambda: state(subject) == "ready")
    subject.stop()


def test_a_download_that_is_too_large(github, tmp_path):
    github.pages["/big"] = (200, bytes(5000))
    with pytest.raises(OnlineError):
        fetch.save(f"{github.base}/big", tmp_path / "big", 4999, lambda part: None, lambda: False, "GitHub")
    assert not (tmp_path / "big").exists()


# -- installing --------------------------------------------------------------


def stage(home, version=NEW, **note):
    for name, content in FILES.items():
        file = home.staged.files(version).joinpath(*name.split("/")[1:])
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)
    home.staged.write(Note(version, **note))


def content(app):
    return {str(file.relative_to(app)).replace("\\", "/"): file.read_bytes() for file in app.rglob("*") if file.is_file()}


def test_versions():
    assert number("1.10.0") > number("1.9.9") and number("2.0") == number("2.0.0") and number("1.0.1") > number("1.0")


def test_only_newer_complete_versions_are_installed(home):
    assert home.staged.installable("1.0.0") is None
    stage(home)
    assert home.staged.installable("1.0.0") and not home.staged.installable(NEW) and not home.staged.installable("100.0")
    (home.staged.files(NEW) / "SoloQ.exe").unlink()
    assert not home.staged.installable("1.0.0")
    stage(home, attempts=ATTEMPTS)
    assert not home.staged.installable("1.0.0")
    (home.update / "staged.json").write_text('{"version": "../x"}')
    assert home.staged.read() is None


def test_installing_restarts_through_the_desktop_app(home, github, make):
    subject = make()
    with pytest.raises(OnlineError):
        subject.install()
    stage(home)
    subject = make()
    calls = []
    subject.on_install = lambda: calls.append("install")
    subject.install()
    assert calls == ["install"]


def test_a_failed_installation_is_told_once_and_not_repeated_for_ever(home, github, make):
    stage(home, attempts=1, error="It was in use.", unread=True)
    first = make().status()
    assert (first["state"], first["installFailed"], first["error"]) == ("ready", True, "It was in use.")
    assert make().status()["installFailed"] is False
    stage(home, attempts=ATTEMPTS, error="It was in use.", unread=True)
    github.publish()
    subject = make()
    assert subject.status()["state"] == "error"
    subject._clean_up()
    assert not home.staged.files(NEW).exists() and home.staged.read().version == NEW
    subject._quietly(subject._check_and_download)
    assert state(subject) == "error" and len(github.asked) == 1, "not downloaded again by itself"
    subject.check()  # the user asks for it
    wait(lambda: state(subject) == "ready")


def test_an_installed_version_is_cleaned_up(home, github, make, monkeypatch):
    stage(home)
    monkeypatch.setattr(app_update, "__version__", NEW)
    (home.app / "_internal.0123abcd.old").mkdir()
    (home.app / "SoloQ.exe.0123abcd.old").write_bytes(b"")
    (home.app / "backup.old").write_bytes(b"mine")
    subject = make()
    assert state(subject) == "idle"
    subject._clean_up()
    assert list(home.update.iterdir()) == []
    assert sorted(entry.name for entry in home.app.iterdir()) == ["SoloQ.exe", "_internal", "backup.old", "notes.txt"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
class TestSwap:
    @pytest.fixture(autouse=True)
    def module(self):
        from soloq.desktop import install

        self.install = install

    def test_all_files_are_replaced_and_others_stay(self, home):
        stage(home)
        self.install.swap(home.staged.files(NEW), home.app)
        assert content(home.app) == {
            "SoloQ.exe": b"new exe", "SoloQ.exe.config": b"<configuration/>", "_internal/lib/a.dll": b"new dll", "notes.txt": b"mine",
        }  # fmt: skip

    def test_a_file_in_use_puts_everything_back(self, home):
        stage(home)
        before = content(home.app)
        with (home.app / "_internal" / "lib" / "a.dll").open("rb"), pytest.raises(PermissionError):
            self.install.swap(home.staged.files(NEW), home.app, patience=0.3)
        assert content(home.app) == before

    @pytest.mark.parametrize("fails_at", range(1, 6))
    def test_a_failure_at_any_step_puts_everything_back(self, home, monkeypatch, fails_at):
        stage(home)
        before = content(home.app)
        real, steps = os.rename, []

        def rename(source, target):
            steps.append(source)
            if len(steps) == fails_at:
                raise OSError("disk gone")
            real(source, target)

        monkeypatch.setattr(self.install.os, "rename", rename)
        with pytest.raises(OSError, match="disk gone"):
            self.install.swap(home.staged.files(NEW), home.app, patience=0)
        assert content(home.app) == before

    def test_a_full_disk_changes_nothing(self, home, monkeypatch):
        stage(home)
        before = content(home.app)
        monkeypatch.setattr(self.install.shutil, "copy2", lambda *a: (_ for _ in ()).throw(OSError(28, "full")))
        with pytest.raises(OSError):
            self.install.swap(home.staged.files(NEW), home.app)
        assert content(home.app) == before

    def test_a_version_that_does_not_start_is_given_up(self, home):
        stage(home)  # its SoloQ.exe is no program
        paths = SimpleNamespace(update=home.update)
        assert "doesn't start" in self.install.launch(paths)
        assert not home.staged.installable("1.0.0") and home.staged.read().unread

    def test_from_source_nothing_is_installed_at_start(self, home):
        stage(home)
        assert self.install.at_start(SimpleNamespace(update=home.update)) is False
        assert home.staged.read().attempts == 0


# -- FFmpeg ------------------------------------------------------------------


@pytest.fixture
def no_ffmpeg(monkeypatch):
    real = ffmpeg.find()
    monkeypatch.setattr(ffmpeg, "_found", None)
    monkeypatch.setattr(ffmpeg, "_from_winget", lambda: None)
    monkeypatch.setattr(programs.shutil, "which", lambda name: None)
    monkeypatch.delenv("SOLOQ_FFMPEG", raising=False)
    monkeypatch.setattr(programs, "_own", None)
    return real


def offer(monkeypatch, github, data, digest=None):
    file = {
        "url": "https://files.pythonhosted.org/ffmpeg.whl", "filename": "imageio_ffmpeg-0.8.2-py3-none-win_amd64.whl",
        "packagetype": "bdist_wheel", "size": len(data), "digests": {"sha256": digest or hashlib.sha256(data).hexdigest()},
    }  # fmt: skip
    monkeypatch.setattr(PyPI, "_release", lambda self, package, version=None: {"info": {}, "urls": [file]})
    github.pages["/ffmpeg.whl"] = (200, data)
    save = fetch.save
    monkeypatch.setattr(tools_module.fetch, "save", lambda url, *rest: save(f"{github.base}/ffmpeg.whl", *rest))


def test_ffmpeg_is_fetched_and_used(tmp_path, monkeypatch, github, no_ffmpeg):
    monkeypatch.setattr(tools_module, "_MAX_WHEEL", 1 << 30)  # the one on this computer may be a larger build
    monkeypatch.setattr(tools_module, "_MAX_UNPACKED", 1 << 30)
    offer(monkeypatch, github, zipped({"imageio_ffmpeg/__init__.py": b"", "imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe": no_ffmpeg.read_bytes()}))
    ready = threading.Event()
    events = Events()
    subject = Tools(tmp_path / "tools", events, ready.set)
    assert subject.status() == {"ffmpeg": False, "busy": False, "progress": 0.0, "error": None}
    assert subject.install()["busy"] is True
    assert ready.wait(60), subject.status()
    assert subject.status()["ffmpeg"] is True and ffmpeg.find() == tmp_path / "tools" / "ffmpeg.exe"
    assert [entry.name for entry in (tmp_path / "tools").iterdir()] == ["ffmpeg.exe"]
    assert events.sent[-1] == ("tools", subject.status())


@pytest.mark.parametrize("files, digest", [({"imageio_ffmpeg/binaries/ffmpeg-7.exe": b"no program"}, None), ({"imageio_ffmpeg/x.py": b""}, None), ({}, "0" * 64)])
def test_a_useless_ffmpeg_is_refused(tmp_path, monkeypatch, github, no_ffmpeg, files, digest):
    offer(monkeypatch, github, zipped(files), digest)
    subject = Tools(tmp_path / "tools", Events(), lambda: pytest.fail("not ready"))
    subject.install()
    wait(lambda: subject.status()["error"])
    assert subject.status()["ffmpeg"] is False and not list((tmp_path / "tools").iterdir())


def test_downloads_wait_for_ffmpeg(app, monkeypatch):
    from conftest import online

    real = ffmpeg.find
    monkeypatch.setattr(ffmpeg, "find", lambda: None)
    app.downloader.start()
    app.downloader.enqueue([online(1)])
    time.sleep(0.1)
    assert [job["status"] for job in app.downloader.snapshot()["jobs"]] == ["queued"] and not app.downloader.fetches
    monkeypatch.setattr(ffmpeg, "find", real)
    app.downloader.wake()
    wait(lambda: app.downloader.snapshot()["jobs"][0]["status"] == "done", 20)


# -- API ---------------------------------------------------------------------


def test_parts_are_what_the_build_produces():
    assert PARTS[-1] == "SoloQ.exe", "the program itself is replaced last"
    assert (Path(__file__).resolve().parent.parent / "tools" / "SoloQ.exe.config").is_file()
