"""What the API needs from the desktop window. The desktop part implements it; tests use a fake."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, Protocol

from .errors import ApiError


@dataclass(frozen=True, slots=True)
class PlayerStatus:
    playing: bool = False
    title: str = ""
    artist: str = ""
    liked: bool | None = None  # None: not in the library, so it can't be liked


@dataclass(frozen=True, slots=True)
class Look:
    """The part of the look that only the native window can show."""

    color: str  # of the title bar, "#rrggbb"
    dark: bool
    zoom: int  # percent


class Shell(Protocol):
    desktop: bool

    def show(self) -> None: ...
    def fullscreen(self, on: bool) -> None: ...
    def look(self, look: Look) -> None: ...
    def pick_folder(self, start: Path) -> str | None: ...
    def reveal(self, file: Path) -> None: ...
    def player_changed(self, status: PlayerStatus) -> None: ...


class NoShell:
    """For `--serve`, where there is no window to control."""

    desktop = False

    def show(self) -> None:
        self._refuse()

    def fullscreen(self, on: bool) -> None:
        self._refuse()

    def look(self, look: Look) -> None:
        self._refuse()

    def pick_folder(self, start: Path) -> str | None:
        self._refuse()

    def reveal(self, file: Path) -> None:
        self._refuse()

    def player_changed(self, status: PlayerStatus) -> None:
        pass

    def _refuse(self) -> NoReturn:
        raise ApiError("invalid", "This only works in the SoloQ window.")
