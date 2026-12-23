"""FFmpeg: finding it and converting audio to MP3."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from .errors import Stopped
from .programs import locate

_POLL_SECONDS = 0.1
_found: Path | None = None


class FFmpegError(Exception):
    pass


def find() -> Path | None:
    """Remembered once found, so FFmpeg installed while the app runs is picked up."""
    global _found
    if _found is None or not _found.is_file():
        _found = locate("ffmpeg") or _from_winget()
    return _found


def _from_winget() -> Path | None:
    """A winget install changes PATH only for programs started afterwards."""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    winget = Path(local) / "Microsoft/WinGet"
    candidates = [winget / "Links/ffmpeg.exe", *sorted(winget.glob("Packages/*FFmpeg*/ffmpeg-*/bin/ffmpeg.exe"), reverse=True)]
    return next((file for file in candidates if file.is_file()), None)


def to_mp3(
    source: Path,
    target: Path,
    quality: str,
    duration: float | None,
    on_progress: Callable[[float], None],
    should_stop: Callable[[], bool],
) -> None:
    """Convert to MP3 at 320, 256, 192, 128 kb/s or "v0". Raises Stopped or FFmpegError."""
    program = find()
    if program is None:
        raise FFmpegError("FFmpeg wasn't found.")
    rate = ["-q:a", "0"] if quality == "v0" else ["-b:a", f"{int(quality)}k"]
    command = [
        str(program), "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
        "-i", str(source), "-map", "0:a:0", "-map_metadata", "-1",
        "-c:a", "libmp3lame", *rate, "-id3v2_version", "0", "-f", "mp3",
        "-progress", "pipe:1", "-stats_period", "0.2", str(target),
    ]  # fmt: skip
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",
        creationflags=_quiet_flags(),
    )
    done_seconds = 0.0
    errors: list[str] = []

    def read_progress() -> None:
        nonlocal done_seconds
        for line in process.stdout:
            name, _, value = line.partition("=")
            if name == "out_time_us" and value.strip().isdigit():
                done_seconds = int(value) / 1_000_000

    readers = [
        threading.Thread(target=read_progress, daemon=True),
        threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True),
    ]
    for reader in readers:
        reader.start()
    finished = False
    try:
        while True:
            if should_stop():
                raise Stopped
            try:
                code = process.wait(_POLL_SECONDS)
                break
            except subprocess.TimeoutExpired:
                if duration:
                    on_progress(min(done_seconds / duration, 1.0))
        for reader in readers:
            reader.join(1)
        if code != 0 or not target.is_file() or target.stat().st_size == 0:
            raise FFmpegError("".join(errors).strip()[-500:] or f"FFmpeg stopped with code {code}.")
        finished = True
        on_progress(1.0)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        for reader in readers:
            reader.join(1)
        process.stdout.close()
        process.stderr.close()
        if not finished:
            target.unlink(missing_ok=True)


def _quiet_flags() -> int:
    """No console window, and playback goes before conversion."""
    if sys.platform != "win32":
        return 0
    return subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
