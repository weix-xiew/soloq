"""Draw the SoloQ mark into soloq/assets and the iPhone app. Run: python tools/make_icon.py"""

from __future__ import annotations

import io
import math
import struct
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "soloq" / "assets"
PHONE_ICON = ROOT / "ios" / "SoloQ" / "Assets.xcassets" / "AppIcon.appiconset" / "icon.png"
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)

BACKGROUND = "#14110d"
RING = "#F2B25C"
TAIL = "#FBF3E6"


def draw(size: int) -> Image.Image:
    """The mark on a transparent canvas; small sizes get heavier strokes and no gap around the tail."""
    factor = max(4, 1024 // size)
    side = size * factor
    small = size <= 24
    stroke = side * (0.150 if small else 0.125 if size <= 48 else 0.110)
    radius = side * (0.335 if small else 0.300)
    centre = side * (0.480 if small else 0.485)

    image = Image.new("RGBA", (side, side))
    canvas = ImageDraw.Draw(image)
    canvas.rounded_rectangle((0, 0, side - 1, side - 1), side * 0.22, fill=BACKGROUND)
    canvas.ellipse(_box(centre, centre, radius), outline=RING, width=round(stroke))

    # The tail runs along the diagonal and is centred on the ring's stroke.
    middle = centre + (radius - stroke / 2) * math.sqrt(0.5) + side * 0.028
    reach = side * (0.125 if small else 0.118)
    if not small:
        _bar(canvas, middle, reach, stroke * 1.62, BACKGROUND)
    _bar(canvas, middle, reach, stroke, TAIL)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def _box(x: float, y: float, radius: float) -> tuple[float, float, float, float]:
    return x - radius, y - radius, x + radius, y + radius


def _bar(canvas: ImageDraw.ImageDraw, middle: float, reach: float, width: float, colour: str) -> None:
    """A flat-ended diagonal bar through (middle, middle)."""
    side = width / 2 * math.sqrt(0.5)
    start, end = middle - reach, middle + reach
    canvas.polygon(
        [(start + side, start - side), (end + side, end - side), (end - side, end + side), (start - side, start + side)],
        fill=colour,
    )


def write_ico(path: Path, images: list[Image.Image]) -> None:
    """Pillow would scale one image to every size; each of ours is drawn for its own."""
    files = []
    for image in images:
        buffer = io.BytesIO()
        image.save(buffer, "PNG", optimize=True)
        files.append(buffer.getvalue())
    offset = 6 + 16 * len(images)
    header = struct.pack("<HHH", 0, 1, len(images))
    for image, data in zip(images, files, strict=True):
        side = image.width % 256  # 0 stands for 256
        header += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path.write_bytes(header + b"".join(files))


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    write_ico(ASSETS / "icon.ico", [draw(size) for size in SIZES])
    draw(512).save(ASSETS / "icon.png", optimize=True)
    # iOS rounds the corners itself and wants no transparency.
    full = Image.new("RGB", (1024, 1024), BACKGROUND)
    mark = draw(1024)
    full.paste(mark, mask=mark)
    full.save(PHONE_ICON, optimize=True)


if __name__ == "__main__":
    main()
