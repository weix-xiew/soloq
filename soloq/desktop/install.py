"""Putting a downloaded version of SoloQ in place of the running one.

A running program can't replace its own files, so the new SoloQ.exe does it, started from where it was unpacked:

1. The old version starts it (`launch`) and closes as soon as it reports that it works.
2. The new one (`run`) waits for that, swaps the files, and starts SoloQ from its usual place.

If anything goes wrong, the old files are put back and the old version starts again. Because the new version does the
work itself, one that can't even start never replaces anything.
"""

from __future__ import annotations

import ctypes
import logging
import os
import shutil
import subprocess
import sys
import time
import uuid
import winreg
from ctypes import wintypes
from pathlib import Path

from .. import __version__
from ..core.paths import Paths
from ..core.staged import ATTEMPTS, PARTS, Staged
from .instance import Instance

_START_SECONDS = 40  # a virus scanner may want to look at the new files first
_CLOSE_SECONDS = 60
_PATIENCE = 12.0  # for files that are still in use
_SYNCHRONIZE = 0x100000

_APPS = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
_ENTRY = "{7C1E6F0B-52D7-4B0E-9A53-5010A11C0001}_is1"  # AppId in tools/SoloQ.iss

log = logging.getLogger("soloq.install")

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.SetDllDirectoryW.argtypes = [wintypes.LPCWSTR]


def tell_windows(folder: Path, entry: str = rf"{_APPS}\{_ENTRY}") -> None:
    """After an update, show the new version in the list of installed apps. Copies from the zip aren't listed."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, entry, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
            place = Path(winreg.QueryValueEx(key, "InstallLocation")[0])
            if place.resolve() == folder.resolve() and winreg.QueryValueEx(key, "DisplayVersion")[0] != __version__:
                winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, __version__)
    except OSError:
        pass  # not installed with the installer


# -- in the old version ------------------------------------------------------


def at_start(paths: Paths) -> bool:
    """Install a waiting update before the window opens. True when this process has to make way for it."""
    staged = Staged(paths.update)
    note = staged.installable(__version__) if getattr(sys, "frozen", False) else None
    if note is None or note.unread:  # an installation has just failed: tell the user first
        return False
    return launch(paths) is None


def launch(paths: Paths) -> str | None:
    """Start the new version as the installer. Returns why that failed, or None: then this process has to end."""
    staged = Staged(paths.update)
    note = staged.installable(__version__)
    if note is None:
        return "There is no update to install."
    note.attempts += 1
    note.error, note.unread = None, False
    staged.write(note)
    staged.ready_file.unlink(missing_ok=True)
    folder = staged.files(note.version)
    helper = None
    try:
        helper = _start(
            folder / "SoloQ.exe", ["--install", str(Path(sys.executable).resolve().parent), "--after", str(os.getpid())], folder
        )
        deadline = time.monotonic() + _START_SECONDS
        while time.monotonic() < deadline:
            if staged.ready_file.exists():
                return None
            if helper.poll() is not None:
                break
            time.sleep(0.05)
    except OSError:
        log.exception("The new version couldn't be started")
    if helper and helper.poll() is None:
        helper.kill()
    note.error = f"SoloQ {note.version} doesn't start on this computer, so you still have {__version__}."
    note.attempts, note.unread = ATTEMPTS, True  # trying the same files again would change nothing
    staged.write(note)
    return note.error


# -- in the new version ------------------------------------------------------


def run(target: Path, after: int) -> int:
    """Replace the app in `target` with the one this process was started from. Returns the exit code."""
    paths = Paths()
    _log_to(paths.log)
    staged = Staged(paths.update)
    note = staged.read()
    origin = Path(sys.executable).resolve().parent
    if note is None or not (target / "SoloQ.exe").is_file() or origin == target.resolve():
        return 2
    old = _kernel32.OpenProcess(_SYNCHRONIZE, False, after)
    staged.ready_file.write_text(str(os.getpid()), "utf-8")
    instance = Instance(paths)
    try:
        if old and _kernel32.WaitForSingleObject(old, _CLOSE_SECONDS * 1000) != 0:
            raise TimeoutError("The old version is still running.")
        if not _claim(instance):  # SoloQ was opened again in the meantime
            raise TimeoutError("Another SoloQ is running.")
        swap(origin, target)
    except Exception as error:
        log.exception("SoloQ %s couldn't be installed", note.version)
        note.error = f"SoloQ {note.version} couldn't be installed, so you still have the old version. {_reason(error)}"
        note.unread = True
        staged.write(note)
    finally:
        if old:
            _kernel32.CloseHandle(old)
        staged.ready_file.unlink(missing_ok=True)
        instance.release()
    _start(target / "SoloQ.exe", [], target)
    return 0


def _claim(instance: Instance) -> bool:
    """Keeps SoloQ from starting while its files are replaced."""
    deadline = time.monotonic() + _PATIENCE
    while not instance.claim():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.1)
    return True


def swap(origin: Path, target: Path, patience: float = _PATIENCE) -> None:
    """Replace the app's files. Afterwards either all of them are new, or all of them are the old ones."""
    token = uuid.uuid4().hex[:8]
    fresh = {part: target / f"{part}.{token}.new" for part in PARTS}
    aside = {part: target / f"{part}.{token}.old" for part in PARTS}
    try:
        for part in PARTS:  # the slow part comes first, while the old version is still complete
            if (origin / part).is_dir():
                shutil.copytree(origin / part, fresh[part])
            else:
                shutil.copy2(origin / part, fresh[part])
        moved: list[tuple[Path, Path]] = []
        try:
            for part in PARTS:
                if (target / part).exists():
                    _rename(target / part, aside[part], patience)
                    moved.append((target / part, aside[part]))
            for part in PARTS:
                _rename(fresh[part], target / part, patience)
                moved.append((fresh[part], target / part))
        except OSError:
            for before, after in reversed(moved):
                _rename(after, before, patience)
            raise
    finally:
        for leftover in fresh.values():
            _delete(leftover)
    for leftover in aside.values():
        _delete(leftover)  # what is still in use goes at the next start


def _rename(source: Path, target: Path, patience: float) -> None:
    """Virus scanners and closing processes hold on to files for a moment."""
    deadline = time.monotonic() + patience
    while True:
        try:
            os.rename(source, target)
            return
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.2)


def _delete(entry: Path) -> None:
    if entry.is_dir():
        shutil.rmtree(entry, ignore_errors=True)
    else:
        try:
            entry.unlink(missing_ok=True)
        except OSError:
            pass


def _reason(error: Exception) -> str:
    if isinstance(error, TimeoutError):
        return str(error)
    if isinstance(error, PermissionError):
        return "One of its files is in use by another program. Restart the computer and try again."
    if isinstance(error, OSError) and error.errno == 28:
        return "There isn't enough space on the disk."
    return "Try again later."


def _start(program: Path, arguments: list[str], folder: Path) -> subprocess.Popen[bytes]:
    """Start a SoloQ.exe that has nothing to do with this one."""
    # Both would be inherited: PyInstaller's idea of where the app lives, and the folder Windows takes DLLs from.
    environment = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    _kernel32.SetDllDirectoryW(None)
    try:
        return subprocess.Popen(
            [str(program), *arguments],
            cwd=folder,
            env=environment,
            close_fds=True,
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        )
    finally:
        _kernel32.SetDllDirectoryW(getattr(sys, "_MEIPASS", None))  # this process may have to go on


def _log_to(file: Path) -> None:
    handler = logging.FileHandler(file, encoding="utf-8", delay=True)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(handler)
