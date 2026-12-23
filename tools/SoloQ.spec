# PyInstaller recipe for dist/SoloQ/SoloQ.exe. Run through tools/build.ps1.
import os
import sys
from importlib.util import find_spec
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent

# Settings can install a newer yt-dlp next to the app. It may import parts of the standard library that
# today's version doesn't, so everything a downloader could reasonably need goes in.
SKIP = {"antigravity", "idlelib", "lib2to3", "test", "this", "tkinter", "turtle", "turtledemo", "ensurepip", "venv", "pydoc", "unittest"}
STDLIB = [name for name in sys.stdlib_module_names if not name.startswith("_") and name not in SKIP and find_spec(name)]
STDLIB += [
    module
    for package in ("asyncio", "concurrent", "email", "encodings", "html", "http", "importlib", "json", "urllib", "xml")
    for module in collect_submodules(package)
]

# Where the app looks for new versions of itself, see soloq/__init__.py.
repository = Path(workpath) / "repository.txt"
repository.parent.mkdir(parents=True, exist_ok=True)
repository.write_text(os.environ.get("SOLOQ_REPOSITORY", ""), "utf-8")

analysis = Analysis(
    [str(ROOT / "tools" / "entry.py")],
    pathex=[str(ROOT)],
    datas=[
        (str(ROOT / "soloq" / "static"), "soloq/static"),
        (str(ROOT / "soloq" / "assets"), "soloq/assets"),
        (str(repository), "soloq"),
        *collect_data_files("ytmusicapi"),
        *collect_data_files("yt_dlp_ejs"),
        *copy_metadata("ytmusicapi"),
    ],
    hiddenimports=["pystray._win32", "yt_dlp_ejs", *STDLIB],
    excludes=[
        "tkinter", "unittest", "pydoc", "pytest", "httpx", "numpy", "IPython", "setuptools", "pip",
        "PIL.ImageTk", "PIL.ImageQt", "PIL._avif", "PIL.AvifImagePlugin", "webview.platforms.cef",
        "webview.platforms.qt", "webview.platforms.gtk", "webview.platforms.cocoa", "webview.platforms.android",
    ],
)
bundle = PYZ(analysis.pure)
exe = EXE(
    bundle,
    analysis.scripts,
    exclude_binaries=True,
    name="SoloQ",
    icon=str(ROOT / "soloq" / "assets" / "icon.ico"),
    console=False,
    upx=False,
)
COLLECT(exe, analysis.binaries, analysis.datas, name="SoloQ", upx=False)
