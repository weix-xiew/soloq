"""Window placement, closing and the single instance, without opening a window."""

from __future__ import annotations

import itertools
import json
import os
import sys
import threading
import time
from types import SimpleNamespace

import pytest

if sys.platform != "win32":
    pytest.skip("Windows only", allow_module_level=True)

from soloq.api.security import Session
from soloq.api.shell import Look, PlayerStatus
from soloq.core.paths import ASSETS_DIR, Paths
from soloq.desktop import instance as instance_module
from soloq.desktop import win32
from soloq.desktop.instance import Instance
from soloq.desktop.placement import STANDARD_LOOK, hides_on_close, is_maximized, opening_look, opening_rect
from soloq.desktop.tray import Tray

SCREEN = (0, 0, 1920, 1032)
LEFT = (-1920, 0, 1920, 1032)


def saved(x=100, y=80, width=1301, height=777, dpi=96, **more):
    return {"x": x, "y": y, "width": width, "height": height, "dpi": dpi, **more}


# -- placement ---------------------------------------------------------------


def test_first_start_is_centred():
    assert opening_rect(None, [SCREEN], 96) == (320, 106, 1280, 820)


def test_default_size_follows_the_scale_but_fits_the_screen():
    assert opening_rect(None, [(0, 0, 3840, 2100)], 192)[2:] == (2560, 1640)
    assert opening_rect(None, [SCREEN], 144) == (0, 0, 1920, 1032)


@pytest.mark.parametrize("dpi", [96, 120, 144, 168, 192])
def test_reopening_changes_nothing(dpi):
    big = (0, 0, 5000, 5000)
    for width in range(1200, 1210):
        rect = opening_rect(saved(width=width, dpi=dpi), [big], dpi)
        assert rect == (100, 80, width, 777)


def test_size_follows_a_new_scale():
    assert opening_rect(saved(width=1200, height=800), [(0, 0, 3840, 2100)], 144) == (100, 80, 1800, 1200)


def test_second_screen_is_kept_and_a_missing_one_is_not():
    assert opening_rect(saved(x=-1500), [SCREEN, LEFT], 96)[:2] == (-1500, 80)
    x, y, width, height = opening_rect(saved(x=-1500), [SCREEN], 96)
    assert (width, height) == (1301, 777) and 0 <= x and x + width <= 1920 and 0 <= y


@pytest.mark.parametrize("broken", [{}, [], 5, saved(width=0), saved(dpi=0), saved(x="1"), saved(height=1.5), {"width": 900, "height": 700}])
def test_broken_memory(broken):
    assert opening_rect(broken, [SCREEN], 96) == opening_rect(None, [SCREEN], 96)


def test_maximized():
    assert is_maximized(saved(maximized=True))
    assert not any(map(is_maximized, (None, [], saved(), saved(maximized=1))))


# -- closing -----------------------------------------------------------------


def test_closing_hides_only_with_music_and_consent():
    names = ("playing", "background_play", "quitting", "session_ending")
    hiding = [values for values in itertools.product((False, True), repeat=4) if hides_on_close(**dict(zip(names, values)))]
    assert hiding == [(True, True, False, False)]


# -- instance ----------------------------------------------------------------


@pytest.fixture
def paths(tmp_path):
    return Paths(tmp_path / "data")


def test_only_one_instance_per_folder(paths, tmp_path):
    first, second, elsewhere = Instance(paths), Instance(paths), Instance(Paths(tmp_path / "other"))
    assert first.claim() and first.claim()
    assert not second.claim()
    assert elsewhere.claim()
    first.release()
    assert second.claim()
    second.release()
    elsewhere.release()


def test_instance_file(paths):
    instance = Instance(paths)
    instance.claim()
    instance.announce(Session(8700, "secret"))
    assert json.loads(paths.instance.read_text()) == {"port": 8700, "token": "secret", "pid": os.getpid()}
    instance.release()
    assert not paths.instance.exists()
    instance.release()


def test_release_leaves_the_file_of_the_running_instance(paths):
    first, second = Instance(paths), Instance(paths)
    first.claim()
    first.announce(Session(8700, "secret"))
    second.claim()
    second.release()
    assert paths.instance.exists()
    first.release()


def test_stale_file_does_not_stop_a_start(paths):
    paths.instance.write_text('{"port": 8719, "token": "old", "pid": 4}')
    instance = Instance(paths)
    assert instance.claim_or_show(patience=0)
    instance.release()


@pytest.mark.parametrize("content", ["", "{", "[]", "null", '{"port": "8719"}', '{"port": 0, "token": "x", "pid": 1}', '{"port": 8719, "token": "ž", "pid": 1}'])
def test_unusable_file_while_another_one_runs(paths, content):
    other, instance = Instance(paths), Instance(paths)
    other.claim()
    paths.instance.write_text(content, "utf-8")
    with pytest.raises(TimeoutError):
        instance.claim_or_show(patience=0)
    other.release()


def test_takes_over_when_the_other_one_ends(paths):
    other, instance = Instance(paths), Instance(paths)
    other.claim()
    threading.Timer(0.3, other.release).start()
    assert instance.claim_or_show(patience=5)
    instance.release()


def test_second_start_shows_the_first(paths, monkeypatch):
    from http.server import BaseHTTPRequestHandler, HTTPServer

    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))  # unread, Windows would reset the connection
            seen.append((self.path, self.headers["Cookie"], self.headers["Host"]))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    allowed = []
    monkeypatch.setattr(instance_module, "win32", SimpleNamespace(**{**vars(win32), "allow_foreground": allowed.append}))
    server = next(filter(None, (_listen(HTTPServer, port, Handler) for port in range(8710, 8720))))
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    first, second = Instance(paths), Instance(paths)
    first.claim()
    first.announce(Session(port, "secret"))
    assert second.claim_or_show(patience=2) is False
    server.shutdown()
    server.server_close()
    first.release()
    assert seen == [("/api/window/show", f"soloq_{port}=secret", f"127.0.0.1:{port}")]
    assert allowed == [os.getpid()]


def _listen(kind, port, handler):
    try:
        return kind(("127.0.0.1", port), handler)
    except OSError:
        return None


# -- tray --------------------------------------------------------------------


def test_tray_texts():
    actions = []
    tray = Tray(ASSETS_DIR / "icon.png", on_show=lambda: actions.append("show"), on_player=actions.append, on_quit=lambda: actions.append("quit"))
    assert tray._title() == "SoloQ"
    tray.update(PlayerStatus(True, "Song", "Artist"))
    assert tray._title() == "Song – Artist"
    items = [item for item in tray._menu().items if item.text != "- - - -"]
    assert [item.text for item in items] == ["Show SoloQ", "Pause", "Next", "Previous", "Quit"]
    assert [item.default for item in items] == [True, False, False, False, False]
    for item in items:
        item(None)
    assert actions == ["show", "toggle", "next", "previous", "quit"]
    tray.update(PlayerStatus(False, "x" * 300, ""))
    assert len(tray._title()) == 120
    assert next(iter([item.text for item in tray._menu().items][2:3])) == "Play"


def test_tray_goes_away_at_once():
    before = threading.active_count()
    tray = Tray(ASSETS_DIR / "icon.png", on_show=lambda: None, on_player=lambda action: None, on_quit=lambda: None)
    tray.show()
    tray.hide()
    tray.hide()
    deadline = time.monotonic() + 3
    while threading.active_count() > before and time.monotonic() < deadline:
        time.sleep(0.02)
    assert threading.active_count() <= before


def test_icon_files():
    from PIL import Image

    with Image.open(ASSETS_DIR / "icon.ico") as icon:
        assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= icon.info["sizes"]
    with Image.open(ASSETS_DIR / "icon.png") as icon:
        assert icon.size == (512, 512)


def test_every_module_of_the_app_can_be_loaded():
    import importlib
    import pkgutil

    import soloq

    for module in pkgutil.walk_packages(soloq.__path__, "soloq."):
        if module.name not in ("soloq.__main__", "soloq.services.pictures_android"):  # the second needs a phone
            importlib.import_module(module.name)


def test_the_window_opens_in_the_last_look():
    assert opening_look({"color": "#0a0f1c", "dark": False, "zoom": 120}) == Look("#0a0f1c", False, 120)
    for broken in (None, [], {}, {"color": "red", "dark": True, "zoom": 100}, {"color": "#0a0f1c", "dark": 1, "zoom": 100}, {"color": "#0a0f1c", "dark": True, "zoom": 500}):
        assert opening_look(broken) == STANDARD_LOOK


def test_windows_lists_the_updated_version(tmp_path):
    import winreg

    from soloq import __version__
    from soloq.desktop import install

    entry = rf"Software\SoloQ-test-{os.getpid()}"

    def version():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, entry) as key:
            return winreg.QueryValueEx(key, "DisplayVersion")[0]

    install.tell_windows(tmp_path, entry)  # not installed: nothing happens
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, entry) as key:
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, f"{tmp_path}\\")
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, "0.1")
    try:
        install.tell_windows(tmp_path / "other", entry)
        assert version() == "0.1"
        install.tell_windows(tmp_path, entry)
        assert version() == __version__
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, entry)


def test_the_installer_and_the_app_agree():
    from pathlib import Path

    from soloq.desktop import install

    script = (Path(__file__).resolve().parent.parent / "tools" / "SoloQ.iss").read_text("utf-8-sig")
    assert install._ENTRY.removesuffix("_is1") in script
    assert "CheckForMutexes('SoloQ.Running')" in script


def test_a_typed_letter_cannot_delete_the_library():
    """In a Yes/No message box one letter is an answer, and people type while the uninstaller opens its question."""
    from pathlib import Path

    script = (Path(__file__).resolve().parent.parent / "tools" / "SoloQ.iss").read_text("utf-8-sig")
    question = script[script.index("function WantsDataDeleted") : script.index("procedure CurUninstallStepChanged")]
    assert "SuppressibleTaskDialogMsgBox" in question and "IDYES) = IDNO" in question
    labels = [line for line in script.splitlines() if ".DataKeep=" in line or ".DataDelete=" in line]
    assert len(labels) == 4 and not any("&" in label for label in labels)


# -- taskbar buttons ---------------------------------------------------------


def test_taskbar_buttons():
    from soloq.desktop.thumbbar import specs

    assert [spec.enabled for spec in specs(PlayerStatus())] == [False] * 4
    playing = specs(PlayerStatus(True, "Song", "Artist", False))
    assert [spec.action for spec in playing] == ["previous", "toggle", "next", "like"]
    assert [spec.icon for spec in playing] == ["previous", "pause", "next", "like"]
    assert all(spec.enabled for spec in playing)
    paused = specs(PlayerStatus(False, "Song", "", True))
    assert (paused[1].tip, paused[3].icon) == ("Play", "liked")
    assert [spec.enabled for spec in specs(PlayerStatus(True, "Online", ""))] == [True, True, True, False]


def test_taskbar_icons_differ_and_fit():
    from soloq.desktop.thumbbar import draw

    icons = [draw(name, 16, (255, 255, 255)) for name in ("previous", "play", "pause", "next", "like", "liked")]
    assert len({icon.tobytes() for icon in icons}) == 6
    for icon in icons:
        left, top, right, bottom = icon.getchannel("A").getbbox()
        assert right - left >= 9 and bottom - top >= 9
