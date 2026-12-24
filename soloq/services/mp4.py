"""Puts the pieces of a streamed MP4 together.

YouTube cuts its audio into fragments with an index for each. Not every player opens such a file, so this writes
an ordinary one with a single index. The sound itself is copied, not converted.
"""

from __future__ import annotations

import struct
from collections.abc import Iterator
from itertools import groupby
from pathlib import Path
from typing import BinaryIO

_PARENTS = {b"moov", b"trak", b"edts", b"mdia", b"minf"}


class NotReadable(Exception):
    pass


def join(source: Path, target: Path) -> None:
    """Write `source` to `target` as an ordinary file. Raises NotReadable for anything but fragmented audio."""
    try:
        with source.open("rb") as file, target.open("wb") as out:
            _join(file, out)
    except (struct.error, KeyError, IndexError, StopIteration) as error:
        raise NotReadable(f"{source.name} is damaged or not a fragmented MP4: {error!r}") from error


def _join(file: BinaryIO, out: BinaryIO) -> None:
    moov: bytes | None = None
    sizes: list[int] = []
    lengths: list[int] = []
    runs: list[tuple[int, int, int]] = []  # where in the source, bytes, samples
    for kind, start, header, size in _top(file):
        if kind == b"moov":
            file.seek(start + header)
            moov = file.read(size - header)
            defaults = struct.unpack(">4I", _find(moov, b"mvex", b"trex")[8:24])
        elif kind == b"moof":
            file.seek(start + header)
            traf = _find(file.read(size - header), b"traf")
            offset, run_sizes, run_lengths = _run(traf, defaults)
            runs.append((start + offset, sum(run_sizes), len(run_sizes)))
            sizes += run_sizes
            lengths += run_lengths
    if moov is None or not runs:
        raise NotReadable("There are no fragments.")

    ftyp = _box(b"ftyp", b"M4A \0\0\0\0M4A mp42isom")
    scale = _scale(_find(moov, b"trak", b"mdia", b"mdhd"))
    seconds = sum(lengths) / scale

    def index(first: int) -> bytes:
        offsets, position = [], first
        for _, size, _ in runs:
            offsets.append(position)
            position += size
        return _box(b"moov", _rebuilt(moov, seconds, _tables(moov, sizes, lengths, [run[2] for run in runs], offsets)))

    total = sum(run[1] for run in runs)
    if total >= 2**32 - 2**20:
        raise NotReadable("The file is too large.")
    first = len(ftyp) + len(index(0)) + 8
    out.write(ftyp + index(first) + struct.pack(">I4s", total + 8, b"mdat"))
    for start, size, _ in runs:
        file.seek(start)
        data = file.read(size)
        if len(data) != size:
            raise NotReadable("The file ends too early.")
        out.write(data)


def _top(file: BinaryIO) -> Iterator[tuple[bytes, int, int, int]]:
    """Kind, start, header length and length of every outermost box."""
    end, start = file.seek(0, 2), 0
    while start < end:
        file.seek(start)
        size, kind = struct.unpack(">I4s", file.read(8))
        header = 8
        if size == 1:
            size, header = struct.unpack(">Q", file.read(8))[0], 16
        size = size or end - start
        if size < header or start + size > end:
            raise NotReadable("The file ends too early.")
        yield kind, start, header, size
        start += size


def _boxes(data: bytes) -> Iterator[tuple[bytes, bytes]]:
    start = 0
    while start + 8 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, start)
        if size < 8 or start + size > len(data):
            raise NotReadable("A box is damaged.")
        yield kind, data[start + 8 : start + size]
        start += size


def _find(data: bytes, *path: bytes) -> bytes:
    for name in path:
        data = next(content for kind, content in _boxes(data) if kind == name)
    return data


def _box(kind: bytes, content: bytes) -> bytes:
    return struct.pack(">I4s", len(content) + 8, kind) + content


def _run(traf: bytes, defaults: tuple[int, ...]) -> tuple[int, list[int], list[int]]:
    """Where the samples of a fragment start, counted from the fragment, with their sizes and lengths."""
    _, _, length, size = defaults
    header = _find(traf, b"tfhd")
    flags, at = struct.unpack(">I", header[:4])[0] & 0xFFFFFF, 8
    if flags & 0x1:
        raise NotReadable("The fragments point to fixed places.")
    if flags & 0x2:
        at += 4
    if flags & 0x8:
        length = struct.unpack_from(">I", header, at)[0]
        at += 4
    if flags & 0x10:
        size = struct.unpack_from(">I", header, at)[0]

    first, sizes, lengths = None, [], []
    for run in (content for kind, content in _boxes(traf) if kind == b"trun"):
        flags, count = struct.unpack(">2I", run[:8])
        if not flags & 0x1:
            raise NotReadable("A fragment doesn't say where its sound is.")
        offset = struct.unpack_from(">i", run, 8)[0]
        if first is None:
            first = offset
        elif offset != first + sum(sizes):
            raise NotReadable("The sound of a fragment is not in one piece.")
        at = 12 + (4 if flags & 0x4 else 0)
        fields = [bool(flags & bit) for bit in (0x100, 0x200, 0x400, 0x800)]
        for _ in range(count):
            values = iter(struct.unpack_from(f">{sum(fields)}I", run, at))
            lengths.append(next(values) if fields[0] else length)
            sizes.append(next(values) if fields[1] else size)
            at += 4 * sum(fields)
    return first, sizes, lengths


def _tables(moov: bytes, sizes: list[int], lengths: list[int], counts: list[int], offsets: list[int]) -> bytes:
    """The index: how long, how large and where every sample is."""
    spans = [(len(list(same)), length) for length, same in groupby(lengths)]
    chunks = [(n + 1, count) for n, count in enumerate(counts) if n == 0 or counts[n - 1] != count]
    description = _find(moov, b"trak", b"mdia", b"minf", b"stbl", b"stsd")
    return _box(
        b"stbl",
        _box(b"stsd", description)
        + _box(b"stts", struct.pack(">2I", 0, len(spans)) + b"".join(struct.pack(">2I", *span) for span in spans))
        + _box(b"stsc", struct.pack(">2I", 0, len(chunks)) + b"".join(struct.pack(">3I", *chunk, 1) for chunk in chunks))
        + _box(b"stsz", struct.pack(f">3I{len(sizes)}I", 0, 0, len(sizes), *sizes))
        + _box(b"stco", struct.pack(f">2I{len(offsets)}I", 0, len(offsets), *offsets)),
    )


def _rebuilt(parent: bytes, seconds: float, tables: bytes, scale: int = 0) -> bytes:
    """The old description of the file with the real length and the new index."""
    result = b""
    for kind, content in _boxes(parent):
        if kind == b"mvhd":
            scale = _scale(content)
            content = _with_length(content, 16, 24, round(seconds * scale))
        elif kind == b"tkhd":
            content = _with_length(content, 20, 28, round(seconds * scale))
        elif kind == b"mdhd":
            content = _with_length(content, 16, 24, round(seconds * _scale(content)))
        elif kind == b"stbl":
            result += tables
            continue
        elif kind in _PARENTS:
            content = _rebuilt(content, seconds, tables, scale)
        elif kind == b"elst":
            content = _edited(content, round(seconds * scale))
        elif kind in (b"mvex", b"udta"):  # what only fragments need, and tags, which are written afterwards
            continue
        result += _box(kind, content)
    return result


def _edited(edits: bytes, length: int) -> bytes:
    """Skips the silence that encoders put first. In a fragmented file the length of it all may be left open, as 0."""
    long, count = edits[0] == 1, struct.unpack_from(">I", edits, 4)[0]
    if count == 1 and not any(edits[8 : 16 if long else 12]):
        return edits[:8] + struct.pack(">Q" if long else ">I", length) + edits[16 if long else 12 :]
    return edits


def _scale(header: bytes) -> int:
    return struct.unpack_from(">I", header, 20 if header[0] else 12)[0]


def _with_length(header: bytes, at: int, at_long: int, value: int) -> bytes:
    if header[0]:
        return header[:at_long] + struct.pack(">Q", value) + header[at_long + 8 :]
    return header[:at] + struct.pack(">I", value) + header[at + 4 :]
