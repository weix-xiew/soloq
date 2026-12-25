"""What `covers` needs to do with pictures, done by Pillow. Android has no Pillow: see `pictures_android`."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

Box = tuple[int, int, int, int]


def read(data: bytes, most_pixels: int) -> Image.Image:
    """Upright and without transparency. Raises ValueError for anything that isn't a picture."""
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > most_pixels:
            raise ValueError("too large")
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
            image = image.convert("RGBA")
            backdrop = Image.new("RGBA", image.size, (18, 18, 20, 255))
            image = Image.alpha_composite(backdrop, image)
        return image.convert("RGB")
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError(str(error)) from error


def size(image: Image.Image) -> tuple[int, int]:
    return image.size


def crop(image: Image.Image, box: Box) -> Image.Image:
    return image.crop(box)


def brightest(image: Image.Image, box: Box) -> int:
    """The brightest grey inside the box, 0 to 255."""
    return image.convert("L").crop(box).getextrema()[1]


def square(image: Image.Image, side: int) -> Image.Image:
    return ImageOps.fit(image, (side, side), Image.Resampling.LANCZOS)


def write(image: Image.Image, target: Path, quality: int) -> None:
    image.save(target, "JPEG", quality=quality, optimize=True, progressive=True)


def palette(image: Image.Image) -> list[tuple[float, tuple[int, int, int]]]:
    """Up to 16 colours that make up the picture, each with its share of it."""
    small = image.resize((64, 64), Image.Resampling.BILINEAR).quantize(16, Image.Quantize.MEDIANCUT)
    colours = small.getpalette()
    return [(count / 64**2, tuple(colours[index * 3 : index * 3 + 3])) for count, index in small.getcolors()]
