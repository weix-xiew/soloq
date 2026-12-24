"""The main window: pywebview with WebView2, and the `Shell` the API talks to."""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

import webview

from ..api.shell import Look, PlayerStatus
from ..core.events import EventHub
from ..core.paths import ASSETS_DIR, Paths
from ..data.settings import Settings
from . import win32
from .placement import DEFAULT_SIZE, hides_on_close, is_maximized, opening_look, opening_rect
from .thumbbar import ThumbBar
from .tray import Tray

_MIN_SIZE = (960, 620)
_BROWSER_FLAGS = (
    "--autoplay-policy=no-user-gesture-required",
    # Crossfade and the change of songs have to run on time while the window is hidden.
    "--disable-background-timer-throttling",
    "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
)

_RETRY_SECONDS = 0.25

log = logging.getLogger("soloq.window")


class StartError(Exception):
    """The window can't open; the message is for the user."""


class Window:
    desktop = True

    def __init__(self, url: str, settings: Settings, events: EventHub, paths: Paths) -> None:
        self._url = url
        self._origin = url.split("?")[0]
        self._settings = settings
        self._storage = paths.webview
        self._look = opening_look(settings.private("look"))
        self._status = PlayerStatus()
        self._quitting = False
        self._before_fullscreen: win32.WindowPlacement | None = None
        self._retries = 20
        self._failure: str | None = None
        self._window: webview.Window | None = None

        def on_player(action: str) -> None:
            events.publish("player", {"action": action})

        self._thumbbar = ThumbBar(on_player)
        self._tray = Tray(
            ASSETS_DIR / "icon.png",
            on_show=self.show,
            on_player=on_player,
            on_quit=self.quit,
        )

    def run(self) -> None:
        """Open the window and stay here until it is closed for good. Main thread only."""
        self._require_webview2()
        flags = [os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", ""), *_BROWSER_FLAGS]
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = " ".join(flags).strip()
        webview.settings["ALLOW_FILE_URLS"] = False
        self._window = webview.create_window(
            "SoloQ",
            self._url,
            width=DEFAULT_SIZE[0],
            height=DEFAULT_SIZE[1],
            min_size=_MIN_SIZE,
            background_color=self._look.color,
        )
        self._window.events.before_show += self._before_show
        self._window.events.closing += self._closing
        try:
            webview.start(
                private_mode=False,
                storage_path=str(self._storage),
                icon=str(ASSETS_DIR / "icon.ico"),
                debug=os.environ.get("SOLOQ_DEBUG") == "1",
            )
        finally:
            self._tray.hide()
        if self._failure:
            raise StartError(self._failure)

    def quit(self) -> None:
        self._quitting = True
        self._window.destroy()

    # -- Shell: called from the API's worker threads -----------------------

    def show(self) -> None:
        def appear() -> None:
            self._window.native.webview.Visible = True
            self._window.show()
            win32.bring_to_front(self._hwnd)

        self._on_ui(appear)
        self._tray.hide()

    def fullscreen(self, on: bool) -> None:
        def change() -> None:
            if on == (self._before_fullscreen is not None):
                return
            if on:
                self._before_fullscreen = win32.placement(self._hwnd)
                self._window.toggle_fullscreen()
            else:
                self._window.toggle_fullscreen()
                # pywebview always comes back as a normal window, even if it was maximised.
                win32.set_placement(self._hwnd, self._before_fullscreen)
                self._before_fullscreen = None
                self._tint()

        self._on_ui(change)

    def look(self, look: Look) -> None:
        """Follow the interface, and open like this the next time."""

        def change() -> None:
            self._look = look
            self._tint()
            self._zoom()

        if look != self._look:
            self._on_ui(change)
            self._settings.set_private("look", asdict(look))

    def pick_folder(self, start: Path) -> str | None:
        chosen: list[str] = []

        def ask() -> None:
            chosen.extend(self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=str(start)) or ())

        self._on_ui(ask)
        return chosen[0] if chosen else None

    def reveal(self, file: Path) -> None:
        win32.reveal(file)

    def player_changed(self, status: PlayerStatus) -> None:
        self._status = status
        self._tray.update(status)
        self._on_ui(lambda: self._thumbbar.update(status))

    # -- window events, on the UI thread -----------------------------------

    def _before_show(self) -> None:
        form = self._window.native
        form.is_dark_theme = lambda: self._look.dark  # pywebview would follow the theme of Windows
        self._thumbbar.attach(self._hwnd)
        self._tint()
        self._zoom()
        self._place()
        form.webview.CoreWebView2InitializationCompleted += self._browser_ready
        form.webview.NavigationStarting += self._navigating
        self._start_browser()  # pywebview has done so, but its attempt may have failed before we listened

    def _place(self) -> None:
        """Set the exact place and size. Only possible now: once the window is being shown, this would hide it."""
        import System.Windows.Forms as WinForms

        saved = self._settings.private("window")
        screens = sorted(WinForms.Screen.AllScreens, key=lambda screen: not screen.Primary)
        areas = [(a.X, a.Y, a.Width, a.Height) for a in (screen.WorkingArea for screen in screens)]
        win32.set_normal_rect(self._hwnd, opening_rect(saved, areas, win32.dpi(self._hwnd)))
        if is_maximized(saved):  # only after the line above, which resets it
            self._window.native.WindowState = WinForms.FormWindowState.Maximized

    def _browser_ready(self, _: Any, result: Any) -> None:
        if result.IsSuccess:
            settings = self._window.native.webview.CoreWebView2.Settings
            settings.IsGeneralAutofillEnabled = False
            settings.IsPasswordAutosaveEnabled = False
            settings.IsZoomControlEnabled = False  # the size of the interface is a setting
        elif self._retries:
            # The browser process of the last run is still closing; Microsoft's advice is to try again.
            self._retries -= 1
            threading.Timer(_RETRY_SECONDS, self._on_ui, [self._start_browser]).start()
        else:
            self._failure = (
                "SoloQ couldn't start Microsoft Edge WebView2, which draws its window. "
                "Restart the computer, and if that doesn't help, repair WebView2 in Windows Settings › Apps."
            )
            threading.Thread(target=self.quit).start()  # not from inside WebView2's own event

    def _start_browser(self) -> None:
        """Start WebView2 unless it already runs or is starting; a failed start is repeated."""
        self._window.native.webview.EnsureCoreWebView2Async(None)

    def _navigating(self, _: Any, args: Any) -> None:
        """The window shows SoloQ and nothing else, even if a file or link is dropped on it."""
        if not str(args.Uri).startswith(self._origin):
            args.Cancel = True

    def _closing(self) -> bool:
        """Return False to stay open. No calls into the page here: it could never answer."""
        self._remember_placement()
        if hides_on_close(
            playing=self._status.playing,
            background_play=self._settings["background_play"],
            quitting=self._quitting,
            session_ending=win32.session_ending(),
        ):
            # Hiding the window alone would leave the page drawing at full speed for nobody.
            self._window.native.webview.Visible = False
            self._window.hide()
            self._tray.show()
            return False
        return True

    def _remember_placement(self) -> None:
        current = self._before_fullscreen or win32.placement(self._hwnd)
        rect = current.normal
        self._settings.set_private(
            "window",
            {
                "x": rect.left,
                "y": rect.top,
                "width": rect.right - rect.left,
                "height": rect.bottom - rect.top,
                "dpi": win32.dpi(self._hwnd),
                "maximized": current.maximized,
            },
        )

    # -- helpers -----------------------------------------------------------

    @property
    def _hwnd(self) -> int:
        return self._window.native.Handle.ToInt64()

    def _tint(self) -> None:
        """Title bar in the sidebar's colour, so that both read as one surface."""
        win32.tint_frame(self._hwnd, self._look.color, self._look.dark)

    def _zoom(self) -> None:
        self._window.native.webview.ZoomFactor = self._look.zoom / 100

    def _on_ui(self, work: Callable[[], None]) -> None:
        """Run `work` on the window's thread and wait for it."""
        from System import Action

        self._window.events.shown.wait(20)
        form = self._window.native
        if form.IsDisposed:  # closed in the meantime
            return
        if form.InvokeRequired:
            form.Invoke(Action(work))
        else:
            work()

    @staticmethod
    def _require_webview2() -> None:
        try:
            from webview.platforms import winforms
        except Exception as error:  # .NET is missing or broken
            log.exception("The window toolkit did not load")
            raise StartError("SoloQ couldn't start the .NET Framework. Install the latest Windows updates.") from error
        if not winforms.is_chromium:
            raise StartError(
                "SoloQ needs Microsoft Edge WebView2, which is missing on this computer. "
                "Install it from https://go.microsoft.com/fwlink/p/?LinkId=2124703 and start SoloQ again."
            )
