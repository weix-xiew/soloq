"""Where the window opens and what closing it means. Pure functions, no Windows calls."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from ..api.shell import Look

Rect = tuple[int, int, int, int]  # x, y, width, height in physical pixels

DEFAULT_SIZE = (1280, 820)  # logical pixels
STANDARD_LOOK = Look("#0c0a08", dark=True, zoom=100)
_BASE_DPI = 96
_TITLE_BAR = 32


def opening_rect(saved: Any, areas: Sequence[Rect], dpi: int) -> Rect:
    """The saved rectangle if it still fits a screen, else the default size, centred.

    `areas` are the work areas of the screens, the main one first. Sizes are kept in physical pixels
    together with their DPI: converting to logical pixels and back would round, and the window would
    change a little with every start.
    """
    known = _valid(saved)
    scale = dpi / (saved["dpi"] if known else _BASE_DPI)
    width, height = (saved["width"], saved["height"]) if known else DEFAULT_SIZE
    width, height = round(width * scale), round(height * scale)
    if known:
        handle = (saved["x"] + width // 2, saved["y"] + _TITLE_BAR // 2)
        for area in areas:
            if _contains(area, handle):
                return saved["x"], saved["y"], min(width, area[2]), min(height, area[3])
    x, y, available_width, available_height = areas[0]
    width, height = min(width, available_width), min(height, available_height)
    return x + (available_width - width) // 2, y + (available_height - height) // 2, width, height


def is_maximized(saved: Any) -> bool:
    return isinstance(saved, Mapping) and saved.get("maximized") is True


def opening_look(saved: Any) -> Look:
    """The title bar and zoom of the last time, so that the window doesn't change colour while it opens."""
    if not isinstance(saved, Mapping):
        return STANDARD_LOOK
    colour, dark, zoom = (saved.get(name) for name in ("color", "dark", "zoom"))
    known = isinstance(colour, str) and re.fullmatch("#[0-9a-f]{6}", colour)
    if not known or type(dark) is not bool or type(zoom) is not int or not 80 <= zoom <= 130:
        return STANDARD_LOOK
    return Look(colour, dark, zoom)


def _valid(saved: Any) -> bool:
    if not isinstance(saved, Mapping):
        return False
    if not all(type(saved.get(name)) is int for name in ("x", "y", "width", "height", "dpi")):
        return False
    return saved["width"] > 0 and saved["height"] > 0 and saved["dpi"] > 0


def _contains(area: Rect, point: tuple[int, int]) -> bool:
    x, y, width, height = area
    return x <= point[0] < x + width and y - _TITLE_BAR // 2 <= point[1] < y + height


def hides_on_close(*, playing: bool, background_play: bool, quitting: bool, session_ending: bool) -> bool:
    """Closing keeps the music going only when there is music, the user wants it, and nobody asked to quit."""
    return playing and background_play and not quitting and not session_ending
