"""The buttons under the window's preview on the taskbar: previous, play or pause, next and like."""

from __future__ import annotations

import ctypes
import io
import logging
import math
import uuid
import winreg
from collections.abc import Callable
from ctypes import wintypes
from typing import NamedTuple

from PIL import Image, ImageDraw

from ..api.shell import PlayerStatus

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_comctl32 = ctypes.WinDLL("comctl32")
_ole32 = ctypes.WinDLL("ole32")

_WM_SETTINGCHANGE, _WM_NCDESTROY, _WM_COMMAND = 0x1A, 0x82, 0x111
_THBN_CLICKED = 0x1800
_SM_CXSMICON = 49
_HAS_ICON, _HAS_TIP, _HAS_FLAGS = 2, 4, 8
_ENABLED, _DISABLED = 0, 1
_IN_PROCESS = 1
_ADD, _UPDATE = 15, 16  # places in the method table of ITaskbarList3
_TIP = 260
_THEME = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"

log = logging.getLogger("soloq.thumbbar")


class _Button(ctypes.Structure):
    """THUMBBUTTON"""

    _fields_ = [
        ("mask", wintypes.DWORD),
        ("id", wintypes.UINT),
        ("bitmap", wintypes.UINT),
        ("icon", wintypes.HICON),
        ("tip", wintypes.WCHAR * _TIP),
        ("flags", wintypes.DWORD),
    ]


_Procedure = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, ctypes.c_size_t, ctypes.c_size_t
)
_comctl32.SetWindowSubclass.argtypes = [wintypes.HWND, _Procedure, ctypes.c_size_t, ctypes.c_size_t]
_comctl32.RemoveWindowSubclass.argtypes = [wintypes.HWND, _Procedure, ctypes.c_size_t]
_comctl32.DefSubclassProc.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_comctl32.DefSubclassProc.restype = ctypes.c_ssize_t
_user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
_user32.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, wintypes.UINT]
_user32.GetDpiForWindow.argtypes = [wintypes.HWND]
_user32.CreateIconFromResourceEx.argtypes = [
    ctypes.c_char_p, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD, ctypes.c_int, ctypes.c_int, wintypes.UINT
]
_user32.CreateIconFromResourceEx.restype = wintypes.HICON
_user32.DestroyIcon.argtypes = [wintypes.HICON]
_ole32.CoCreateInstance.argtypes = [ctypes.c_char_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_char_p, ctypes.c_void_p]


class Spec(NamedTuple):
    action: str
    icon: str
    tip: str
    enabled: bool


def specs(status: PlayerStatus) -> list[Spec]:
    """What the buttons show. Always the same number: Windows can't add or remove one later."""
    song = bool(status.title)
    return [
        Spec("previous", "previous", "Previous", song),
        Spec("toggle", "pause", "Pause", song) if status.playing else Spec("toggle", "play", "Play", song),
        Spec("next", "next", "Next", song),
        Spec("like", "liked", "Remove from Liked Songs", True)
        if status.liked
        else Spec("like", "like", "Add to Liked Songs", status.liked is not None),
    ]


class ThumbBar:
    """Use it only on the window's own thread."""

    def __init__(self, on_player: Callable[[str], None]) -> None:
        self._on_player = on_player
        self._status = PlayerStatus()
        self._hwnd = 0
        self._list: ctypes.c_void_p | None = None
        self._there = False
        self._icons: dict[tuple[str, int, bool], int] = {}
        self._procedure = _Procedure(self._receive)  # Windows keeps no reference of its own
        self._created = _user32.RegisterWindowMessageW("TaskbarButtonCreated")

    def attach(self, hwnd: int) -> None:
        """Call before the window is shown: the buttons can only be added once its taskbar button exists."""
        self._hwnd = hwnd
        _comctl32.SetWindowSubclass(hwnd, self._procedure, 1, 0)

    def update(self, status: PlayerStatus) -> None:
        if status != self._status:
            self._status = status
            self._send(_UPDATE)

    def _receive(self, hwnd: int, message: int, wparam: int, lparam: int, _id: int, _data: int) -> int:
        try:
            if message == self._created:  # also when the window comes back from the tray, or Explorer restarts
                self._there = True
                self._send(_ADD)
            elif message == _WM_COMMAND and (wparam >> 16) & 0xFFFF == _THBN_CLICKED:
                self._on_player(specs(self._status)[wparam & 0xFFFF].action)
                return 0
            elif message == _WM_SETTINGCHANGE:  # perhaps between light and dark
                self._send(_UPDATE)
            elif message == _WM_NCDESTROY:
                self._detach()
        except Exception:
            log.exception("The taskbar buttons failed")
        return _comctl32.DefSubclassProc(hwnd, message, wparam, lparam)

    def _detach(self) -> None:
        self._there = False
        _comctl32.RemoveWindowSubclass(self._hwnd, self._procedure, 1)
        for icon in self._icons.values():
            _user32.DestroyIcon(icon)
        self._icons.clear()

    def _send(self, method: int) -> None:
        if not self._there:
            return
        if self._list is None:
            self._list = _taskbar_list()
        size = _user32.GetSystemMetricsForDpi(_SM_CXSMICON, _user32.GetDpiForWindow(self._hwnd) or 96)
        light = _light_taskbar()
        buttons = (_Button * 4)(
            *(
                _Button(
                    _HAS_ICON | _HAS_TIP | _HAS_FLAGS, index, 0, self._icon(spec.icon, size, light), spec.tip,
                    _ENABLED if spec.enabled else _DISABLED,
                )
                for index, spec in enumerate(specs(self._status))
            )
        )
        result = _method(self._list, method, wintypes.HWND, wintypes.UINT, ctypes.c_void_p)(
            self._list, self._hwnd, len(buttons), buttons
        )
        if result < 0:
            log.warning("Windows refused the taskbar buttons: %#x", result & 0xFFFFFFFF)

    def _icon(self, name: str, size: int, light: bool) -> int:
        key = (name, size, light)
        if key not in self._icons:
            data = io.BytesIO()
            draw(name, size, (0, 0, 0) if light else (255, 255, 255)).save(data, "PNG")
            picture = data.getvalue()
            self._icons[key] = _user32.CreateIconFromResourceEx(picture, len(picture), True, 0x30000, size, size, 0)
        return self._icons[key]


def _method(instance: ctypes.c_void_p, place: int, *arguments: type) -> Callable[..., int]:
    table = ctypes.cast(instance, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *arguments)(table[place])


def _taskbar_list() -> ctypes.c_void_p:
    kind = uuid.UUID("56fdf344-fd6d-11d0-958a-006097c9a090").bytes_le
    interface = uuid.UUID("ea1afb91-9e28-4b86-90e9-9e9f8a5eefaf").bytes_le
    made = ctypes.c_void_p()
    result = _ole32.CoCreateInstance(kind, None, _IN_PROCESS, interface, ctypes.byref(made))
    if result < 0 or not made:
        raise OSError(f"No taskbar list: {result & 0xFFFFFFFF:#x}")
    _method(made, 3)(made)  # HrInit
    return made


def _light_taskbar() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _THEME) as key:
            return winreg.QueryValueEx(key, "SystemUsesLightTheme")[0] == 1
    except OSError:
        return False


def draw(name: str, size: int, colour: tuple[int, int, int]) -> Image.Image:
    """One icon. Drawn eight times as large and scaled down, which gives smooth edges at every size."""
    unit = size * 8 / 16  # the shapes below are on a 16 × 16 grid
    shape = Image.new("L", (size * 8, size * 8))
    pen = ImageDraw.Draw(shape)

    def polygon(*points: tuple[float, float]) -> None:
        pen.polygon([(x * unit, y * unit) for x, y in points], fill=255)

    def bar(left: float, top: float, right: float, bottom: float) -> None:
        pen.rounded_rectangle((left * unit, top * unit, right * unit, bottom * unit), 0.5 * unit, fill=255)

    if name == "play":
        polygon((4, 2), (14, 8), (4, 14))
    elif name == "pause":
        bar(3, 2, 6.5, 14)
        bar(9.5, 2, 13, 14)
    elif name == "next":
        polygon((3, 2.5), (11.5, 8), (3, 13.5))
        bar(11.5, 2.5, 13.5, 13.5)
    elif name == "previous":
        polygon((13, 2.5), (4.5, 8), (13, 13.5))
        bar(2.5, 2.5, 4.5, 13.5)
    else:
        turns = [step * math.tau / 180 for step in range(180)]
        heart = [
            (16 * math.sin(t) ** 3, 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
            for t in turns
        ]
        polygon(*((8 + x * 0.42, 7.6 - y * 0.42) for x, y in heart))
        if name == "like":
            pen.polygon([((8 + x * 0.3) * unit, (7.4 - y * 0.3) * unit) for x, y in heart], fill=0)
    picture = Image.new("RGBA", (size, size), (*colour, 0))
    picture.putalpha(shape.resize((size, size), Image.Resampling.LANCZOS))
    return picture
