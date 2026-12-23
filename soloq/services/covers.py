"""Cover images: square JPEGs in two sizes, plus the colour the UI paints around them."""

from __future__ import annotations

import colorsys
import hashlib
import io
import os
import re
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from urllib.parse import urlsplit

import requests
from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import OnlineError, offline

LARGE, SMALL = 720, 160
_MAX_BYTES = 15 * 1024 * 1024
_MAX_PIXELS = 60_000_000
_TIMEOUT = (8, 15)
_HOSTS = ("googleusercontent.com", "ggpht.com", "ytimg.com", "gstatic.com")
_ID = re.compile(r"[0-9a-f]{16}")
_REMEMBERED_URLS = 512


class Covers:
    def __init__(self, folder: Path) -> None:
        self._folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._by_url: OrderedDict[str, tuple[str, str | None]] = OrderedDict()
        self._colors: OrderedDict[str, str | None] = OrderedDict()

    def save(self, data: bytes) -> tuple[str, str | None]:
        return self._save(data, trim_bars=False)

    def download(self, urls: list[str]) -> tuple[str, str | None] | None:
        """Save the first address that gives a usable image."""
        for url in dict.fromkeys(u for u in urls if u):
            with self._lock:
                known = self._by_url.get(url)
            if known and self.path(known[0]):  # songs of one album share their cover
                return known
            try:
                saved = self._save(self._get(url), trim_bars=_host_is(url, "ytimg.com"))
            except (requests.RequestException, OnlineError, OSError):
                continue
            with self._lock:
                self._by_url[url] = saved
                while len(self._by_url) > _REMEMBERED_URLS:
                    self._by_url.popitem(last=False)
            return saved
        return None

    def color(self, url: str) -> str | None:
        """The colour of an online cover, without keeping the picture."""
        with self._lock:
            if url in self._colors:
                return self._colors[url]
        try:
            image = _open(self._get(url))
        except requests.RequestException as error:
            raise offline() from error
        found = vivid_colour(_without_bars(image) if _host_is(url, "ytimg.com") else image)
        with self._lock:
            self._colors[url] = found
            while len(self._colors) > _REMEMBERED_URLS:
                self._colors.popitem(last=False)
        return found

    def path(self, id: str, small: bool = False) -> Path | None:
        if not _ID.fullmatch(id or ""):
            return None
        file = self._file(id, small)
        return file if file.is_file() else None

    def prune(self, used: set[str], min_age: float = 3600) -> int:
        """Delete unused images. Fresh ones may belong to a song that is just being saved."""
        limit = time.time() - min_age
        removed: set[str] = set()
        for file in self._folder.iterdir():
            id = file.name[:16]
            if id in used:
                continue
            try:
                if file.stat().st_mtime <= limit:
                    file.unlink()
                    removed.add(id)
            except OSError:
                continue
        return len(removed)

    # -- internals -------------------------------------------------------

    def _file(self, id: str, small: bool) -> Path:
        return self._folder / (f"{id}_s.jpg" if small else f"{id}.jpg")

    def _get(self, url: str) -> bytes:
        if not url.startswith("https://") or not _host_is(url, *_HOSTS):
            raise OnlineError("invalid", "This image address isn't from YouTube.")
        with requests.get(url, timeout=_TIMEOUT, stream=True) as response:
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_content(65536):
                data += chunk
                if len(data) > _MAX_BYTES:
                    raise OnlineError("invalid", "This image is too large.")
        return bytes(data)

    def _save(self, data: bytes, *, trim_bars: bool) -> tuple[str, str | None]:
        id = hashlib.sha1(data).hexdigest()[:16]
        image = _open(data)
        if trim_bars:
            image = _without_bars(image)
        side = min(image.size)
        small = ImageOps.fit(image, (SMALL, SMALL), Image.Resampling.LANCZOS)
        large = ImageOps.fit(image, (min(LARGE, side),) * 2, Image.Resampling.LANCZOS)
        for picture, is_small, quality in ((large, False, 90), (small, True, 85)):
            self._write(self._file(id, is_small), picture, quality)
        return id, vivid_colour(small)

    def _write(self, target: Path, picture: Image.Image, quality: int) -> None:
        if target.is_file():
            os.utime(target)  # keeps it safe from prune until it is referenced
            return
        partial = target.with_name(f"{target.stem}.{uuid.uuid4().hex}.tmp")
        try:
            picture.save(partial, "JPEG", quality=quality, optimize=True, progressive=True)
            os.replace(partial, target)
        except PermissionError:
            if not target.is_file():  # otherwise another thread saved the same picture first
                raise
        finally:
            partial.unlink(missing_ok=True)


def _host_is(url: str, *domains: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return any(host == domain or host.endswith(f".{domain}") for domain in domains)


def _open(data: bytes) -> Image.Image:
    unreadable = OnlineError("invalid", "SoloQ can't read this image. Use a JPEG, PNG or WebP file.")
    if not data or len(data) > _MAX_BYTES:
        raise unreadable
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > _MAX_PIXELS:
            raise unreadable
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
            image = image.convert("RGBA")
            backdrop = Image.new("RGBA", image.size, (18, 18, 20, 255))
            image = Image.alpha_composite(backdrop, image)
        return image.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise unreadable from error


def _without_bars(image: Image.Image) -> Image.Image:
    """YouTube's 4:3 thumbnails put black bars above and below a widescreen picture."""
    width, height = image.size
    bar = (height - round(width * 9 / 16)) // 2
    if abs(width * 3 - height * 4) > 8 or bar < 4:
        return image
    grey = image.convert("L")
    strips = (grey.crop((0, 0, width, bar - 2)), grey.crop((0, height - bar + 2, width, height)))
    if any(strip.getextrema()[1] > 28 for strip in strips):
        return image
    return image.crop((0, bar, width, height - bar))


def vivid_colour(image: Image.Image) -> str | None:
    """The most characteristic colour as "#rrggbb", or None for a grey picture."""
    palette_image = image.resize((64, 64), Image.Resampling.BILINEAR).quantize(16, Image.Quantize.MEDIANCUT)
    palette = palette_image.getpalette()
    total = 64 * 64
    best, best_score, coloured = None, 0.0, 0.0
    for count, index in palette_image.getcolors():
        red, green, blue = palette[index * 3 : index * 3 + 3]
        _, saturation, value = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
        if saturation < 0.18 or value < 0.16:
            continue
        share = count / total
        coloured += share
        score = share**0.5 * saturation * (0.35 + 0.65 * value)
        if score > best_score:
            best, best_score = f"#{red:02x}{green:02x}{blue:02x}", score
    return best if coloured >= 0.03 else None
