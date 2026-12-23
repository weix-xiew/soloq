"""The few Windows calls that pywebview does not offer.

The libraries are loaded separately here: argument types set on the shared `ctypes.windll`
would also change the calls that pywebview and pystray make.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_shell32 = ctypes.WinDLL("shell32")
_ole32 = ctypes.WinDLL("ole32")
_dwmapi = ctypes.WinDLL("dwmapi")

_ERROR_ALREADY_EXISTS = 183
_SM_SHUTTINGDOWN = 0x2000
_SW_HIDE, _SW_MAXIMIZE, _SW_RESTORE = 0, 3, 9
_WPF_RESTORETOMAXIMIZED = 2
_MB_ICONERROR, _MB_ICONINFORMATION, _MB_SETFOREGROUND = 0x10, 0x40, 0x10000
_DWM_DARK_MODE, _DWM_BORDER_COLOR, _DWM_CAPTION_COLOR = 20, 34, 35


class WindowPlacement(ctypes.Structure):
    """WINDOWPLACEMENT; `normal` is the rectangle of the window when it is not maximised."""

    _fields_ = [
        ("length", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("show", wintypes.UINT),
        ("min_position", wintypes.POINT),
        ("max_position", wintypes.POINT),
        ("normal", wintypes.RECT),
    ]

    @property
    def maximized(self) -> bool:
        return self.show == _SW_MAXIMIZE or bool(self.flags & _WPF_RESTORETOMAXIMIZED)


_user32.GetWindowPlacement.argtypes = [wintypes.HWND, ctypes.POINTER(WindowPlacement)]
_user32.SetWindowPlacement.argtypes = [wintypes.HWND, ctypes.POINTER(WindowPlacement)]
_user32.GetDpiForWindow.argtypes = [wintypes.HWND]
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.SetForegroundWindow.argtypes = [wintypes.HWND]
_user32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
_user32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
_kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CreateMutexW.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.GetCurrentProcess.restype = wintypes.HANDLE
_kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
_shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [wintypes.LPCWSTR]
_shell32.ILCreateFromPathW.argtypes = [wintypes.LPCWSTR]
_shell32.ILCreateFromPathW.restype = ctypes.c_void_p
_shell32.ILFree.argtypes = [ctypes.c_void_p]
_shell32.SHOpenFolderAndSelectItems.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.DWORD]
_dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


def set_app_id(app_id: str) -> None:
    """Give the taskbar button our own identity instead of Python's."""
    _shell32.SetCurrentProcessExplicitAppUserModelID(app_id)


def message_box(text: str, *, error: bool = True) -> None:
    _user32.MessageBoxW(None, text, "SoloQ", (_MB_ICONERROR if error else _MB_ICONINFORMATION) | _MB_SETFOREGROUND)


def tint_frame(hwnd: int, colour: str, dark: bool) -> None:
    """Title bar and border in this colour, with light text if `dark`; Windows 10 only knows the latter."""
    for attribute, value in (
        (_DWM_DARK_MODE, int(dark)), (_DWM_CAPTION_COLOR, _colorref(colour)), (_DWM_BORDER_COLOR, _colorref(colour)),
    ):
        _dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(ctypes.c_int(value)), 4)


def _colorref(colour: str) -> int:
    red, green, blue = bytes.fromhex(colour.lstrip("#"))
    return red | green << 8 | blue << 16


def placement(hwnd: int) -> WindowPlacement:
    found = WindowPlacement(length=ctypes.sizeof(WindowPlacement))
    _user32.GetWindowPlacement(hwnd, ctypes.byref(found))
    return found


def set_placement(hwnd: int, wanted: WindowPlacement) -> None:
    _user32.SetWindowPlacement(hwnd, ctypes.byref(wanted))


def set_normal_rect(hwnd: int, rect: tuple[int, int, int, int]) -> None:
    """Place a window that is not visible yet; x, y, width, height in physical pixels."""
    x, y, width, height = rect
    wanted = placement(hwnd)
    wanted.show, wanted.flags = _SW_HIDE, 0
    wanted.normal = wintypes.RECT(x, y, x + width, y + height)
    set_placement(hwnd, wanted)


def dpi(hwnd: int) -> int:
    return _user32.GetDpiForWindow(hwnd) or 96


def bring_to_front(hwnd: int) -> None:
    if _user32.IsIconic(hwnd):
        _user32.ShowWindow(hwnd, _SW_RESTORE)  # back to maximised, if it was
    _user32.SetForegroundWindow(hwnd)


def allow_foreground(process_id: int) -> None:
    """Pass our right to come to the front on to the running SoloQ."""
    _user32.AllowSetForegroundWindow(process_id)


def session_ending() -> bool:
    """True while Windows signs out or shuts down."""
    return bool(_user32.GetSystemMetrics(_SM_SHUTTINGDOWN))


def create_mutex(name: str) -> int | None:
    """Create a named mutex, or return None when another process has it. It goes away with the process."""
    handle = _kernel32.CreateMutexW(None, False, name)
    exists = ctypes.get_last_error() == _ERROR_ALREADY_EXISTS
    if handle and exists:
        _kernel32.CloseHandle(handle)
    return None if exists or not handle else handle


def close_handle(handle: int) -> None:
    _kernel32.CloseHandle(handle)


def end_process(code: int) -> None:
    """End at once. A normal exit would wait two seconds for .NET, or longer for a request that still runs."""
    _kernel32.TerminateProcess(_kernel32.GetCurrentProcess(), code)


def reveal(file: Path) -> None:
    """Open the folder with the file selected. No command line, so any file name is safe."""
    _ole32.CoInitialize(None)
    try:
        item = _shell32.ILCreateFromPathW(str(file))
        if not item:
            raise FileNotFoundError(file)
        try:
            _shell32.SHOpenFolderAndSelectItems(item, 0, None, 0)
        finally:
            _shell32.ILFree(item)
    finally:
        _ole32.CoUninitialize()
