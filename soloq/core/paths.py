"""Where SoloQ keeps its files."""

from __future__ import annotations

import ctypes
import os
import sys
import uuid
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = PACKAGE_DIR / "static"
ASSETS_DIR = PACKAGE_DIR / "assets"


def _known_folder(folder_id: str) -> Path | None:
    """Ask Windows for a known folder, so redirected folders (OneDrive, D:) are respected."""
    if sys.platform != "win32":
        return None
    guid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(folder_id).bytes_le)
    out = ctypes.c_wchar_p()
    try:
        shell32, ole32 = ctypes.windll.shell32, ctypes.windll.ole32
        if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) != 0:
            return None
        path = Path(out.value)
        ole32.CoTaskMemFree(out)
        return path
    except (OSError, TypeError):
        return None


def default_music_dir() -> Path:
    base = _known_folder("4BD8D571-6D19-48D3-BE97-422220080E43") or Path.home() / "Music"
    return base / "SoloQ"


class Paths:
    """All private data lives under one folder; `SOLOQ_DATA` moves it elsewhere."""

    def __init__(self, root: Path | None = None) -> None:
        if root is None:
            env = os.environ.get("SOLOQ_DATA")
            local = os.environ.get("LOCALAPPDATA")
            root = Path(env) if env else Path(local or Path.home() / ".local/share") / "SoloQ"
        self.root = root
        self.database = root / "library.db"
        self.covers = root / "covers"
        self.temp = root / "temp"
        self.cache = root / "cache"
        self.webview = root / "webview"
        self.engine = root / "engine"
        self.tools = root / "tools"
        self.update = root / "update"
        self.instance = root / "instance.json"
        self.log = root / "soloq.log"
        for folder in (root, self.covers, self.temp, self.cache):
            folder.mkdir(parents=True, exist_ok=True)
