"""The tray icon that stands in for the window while music plays in the background."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

import pystray
from PIL import Image

from ..api.shell import PlayerStatus

_MAX_TITLE = 120  # Windows cuts tooltips at 127 characters


class Tray:
    def __init__(
        self, picture: Path, *, on_show: Callable[[], None], on_player: Callable[[str], None], on_quit: Callable[[], None]
    ) -> None:
        self._picture = picture
        self._on_show, self._on_player, self._on_quit = on_show, on_player, on_quit
        self._lock = threading.Lock()
        self._icon: pystray.Icon | None = None
        self._ready = threading.Event()
        self._status = PlayerStatus()

    def show(self) -> None:
        with self._lock:
            if self._icon is None:
                self._icon = pystray.Icon("SoloQ", Image.open(self._picture), self._title(), self._menu())
                self._ready.clear()
                self._icon.run_detached(self._appear)

    def hide(self) -> None:
        with self._lock:
            icon, self._icon = self._icon, None
        if icon:
            self._ready.wait(2)  # pystray ignores a stop that comes before its loop runs
            icon.stop()

    def update(self, status: PlayerStatus) -> None:
        with self._lock:
            toggled = status.playing != self._status.playing
            self._status = status
            if self._icon:
                self._icon.title = self._title()
                if toggled:
                    self._icon.update_menu()

    def _appear(self, icon: pystray.Icon) -> None:
        icon.visible = True
        self._ready.set()

    def _title(self) -> str:
        status = self._status
        title = " – ".join(part for part in (status.title, status.artist) if part) or "SoloQ"
        return title if len(title) <= _MAX_TITLE else f"{title[: _MAX_TITLE - 1]}…"

    def _menu(self) -> pystray.Menu:
        item, separator = pystray.MenuItem, pystray.Menu.SEPARATOR
        return pystray.Menu(
            item("Show SoloQ", lambda: self._on_show(), default=True),
            separator,
            item(lambda _: "Pause" if self._status.playing else "Play", lambda: self._on_player("toggle")),
            item("Next", lambda: self._on_player("next")),
            item("Previous", lambda: self._on_player("previous")),
            separator,
            item("Quit", lambda: self._on_quit()),
        )
