"""The same as `pictures`, done by Android itself: nobody builds Pillow for its Python 3.14."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from android.graphics import Bitmap, BitmapFactory, Canvas, Color
from java import jarray, jbyte
from java.io import FileOutputStream
from java.nio import ByteBuffer

Box = tuple[int, int, int, int]


def read(data: bytes, most_pixels: int) -> Any:
    look = BitmapFactory.Options()
    look.inJustDecodeBounds = True
    BitmapFactory.decodeByteArray(data, 0, len(data), look)
    if look.outWidth <= 0 or look.outHeight <= 0:
        raise ValueError("not a picture")
    if look.outWidth * look.outHeight > most_pixels:
        raise ValueError("too large")
    image = BitmapFactory.decodeByteArray(data, 0, len(data))
    if image is None:
        raise ValueError("not a picture")
    if not image.hasAlpha():
        return image
    solid = Bitmap.createBitmap(image.getWidth(), image.getHeight(), Bitmap.Config.ARGB_8888)
    canvas = Canvas(solid)
    canvas.drawColor(Color.rgb(18, 18, 20))
    canvas.drawBitmap(image, 0.0, 0.0, None)
    return solid


def size(image: Any) -> tuple[int, int]:
    return image.getWidth(), image.getHeight()


def crop(image: Any, box: Box) -> Any:
    left, top, right, bottom = box
    return Bitmap.createBitmap(image, left, top, right - left, bottom - top)


def brightest(image: Any, box: Box) -> int:
    pixels = _pixels(crop(image, box))
    return max((299 * r + 587 * g + 114 * b) // 1000 for r, g, b in zip(pixels[::4], pixels[1::4], pixels[2::4], strict=True))


def square(image: Any, side: int) -> Any:
    width, height = size(image)
    edge = min(width, height)
    left, top = (width - edge) // 2, (height - edge) // 2
    middle = crop(image, (left, top, left + edge, top + edge))
    while edge // 2 >= side:  # halving keeps fine details from flickering, which one large step would lose
        edge //= 2
        middle = Bitmap.createScaledBitmap(middle, edge, edge, True)
    return Bitmap.createScaledBitmap(middle, side, side, True)


def write(image: Any, target: Path, quality: int) -> None:
    file = FileOutputStream(str(target))
    try:
        if not image.compress(Bitmap.CompressFormat.JPEG, quality, file):
            raise OSError("The picture couldn't be written.")
    finally:
        file.close()


def palette(image: Any) -> list[tuple[float, tuple[int, int, int]]]:
    """Median cut: the box with the widest range of a colour is halved until there are 16."""
    pixels = _pixels(square(image, 64))
    boxes = [list(zip(pixels[::4], pixels[1::4], pixels[2::4], strict=True))]
    while len(boxes) < 16:
        spreads = [max((max(c) - min(c), i) for i, c in enumerate(zip(*box, strict=True))) for box in boxes]
        at = max(range(len(boxes)), key=lambda i: spreads[i][0] * len(boxes[i]) ** 0.5)
        spread, channel = spreads[at]
        if spread == 0:
            break
        box = sorted(boxes.pop(at), key=lambda pixel: pixel[channel])
        boxes += [box[: len(box) // 2], box[len(box) // 2 :]]
    return [(len(box) / 64**2, tuple(sum(c) // len(box) for c in zip(*box, strict=True))) for box in boxes]


def _pixels(image: Any) -> bytes:
    """Red, green, blue and alpha of every pixel."""
    if image.getConfig() != Bitmap.Config.ARGB_8888:
        image = image.copy(Bitmap.Config.ARGB_8888, False)
    room = jarray(jbyte)(image.getByteCount())
    image.copyPixelsToBuffer(ByteBuffer.wrap(room))
    return bytes(room)
