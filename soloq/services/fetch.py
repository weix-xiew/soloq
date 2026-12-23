"""Saving a large file from the internet while hashing it."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from pathlib import Path

import requests

from .errors import OnlineError, Stopped, offline

HEADERS = {"User-Agent": "SoloQ"}
_TIMEOUT = (10, 30)
_REPORT_SECONDS = 0.2


def save(
    url: str,
    target: Path,
    limit: int,
    on_progress: Callable[[float], None],
    should_stop: Callable[[], bool],
    service: str,
) -> str:
    """Download to `target` and return the SHA-256 in hex. Nothing is left behind when it fails."""
    finished = False
    try:
        with requests.get(url, timeout=_TIMEOUT, stream=True, headers=HEADERS) as response:
            response.raise_for_status()
            expected = int(response.headers.get("Content-Length") or 0)
            if expected > limit:
                raise OnlineError("youtube", "The download is larger than expected, so it was refused.")
            digest, size, told = hashlib.sha256(), 0, 0.0
            with target.open("wb") as file:
                for chunk in response.iter_content(256 * 1024):
                    if should_stop():
                        raise Stopped
                    size += len(chunk)
                    if size > limit:
                        raise OnlineError("youtube", "The download is larger than expected, so it was refused.")
                    digest.update(chunk)
                    file.write(chunk)
                    if expected and time.monotonic() - told > _REPORT_SECONDS:
                        told = time.monotonic()
                        on_progress(min(size / expected, 1.0))
        if expected and size < expected:
            raise offline(service)
        finished = True
        return digest.hexdigest()
    except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as error:
        raise offline(service) from error
    except requests.RequestException as error:
        raise OnlineError("youtube", f"{service[0].upper()}{service[1:]} isn't answering right now. Try again later.") from error
    except OSError as error:
        raise OnlineError("invalid", "The download couldn't be saved. Check the free space on your disk.") from error
    finally:
        if not finished:
            target.unlink(missing_ok=True)
