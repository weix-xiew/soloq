"""ID3 tags, in version 2.3 because Windows Explorer and older players read nothing newer."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1, TPE2, TRCK, TYER, WOAS, ID3NoHeaderError, PictureType

_OWN_FRAMES = ("TIT2", "TPE1", "TPE2", "TALB", "TRCK", "TYER", "TDRC", "WOAS")


def write(
    path: Path,
    *,
    title: str,
    artists: Sequence[str],
    album: str | None,
    track_no: int | None,
    year: int | str | None,
    video_id: str,
    cover: bytes | None,
) -> None:
    """Replace the tags SoloQ manages. Without `cover` the picture already in the file stays."""
    try:
        tags = ID3(path, translate=False)
    except ID3NoHeaderError:
        tags = ID3()
    for frame in _OWN_FRAMES:
        tags.delall(frame)
    # One joined value: v2.3 separates values with "/", which would split AC/DC.
    tags.add(TIT2(encoding=1, text=title))
    tags.add(TPE1(encoding=1, text=", ".join(artists)))
    if artists:
        tags.add(TPE2(encoding=1, text=artists[0]))
    if album:
        tags.add(TALB(encoding=1, text=album))
    if track_no:
        tags.add(TRCK(encoding=0, text=str(track_no)))
    if str(year or "").isdigit():
        tags.add(TYER(encoding=0, text=str(year)))
    tags.add(WOAS(url=f"https://www.youtube.com/watch?v={video_id}"))
    if cover:
        tags.delall("APIC")
        tags.add(APIC(encoding=0, mime="image/jpeg", type=PictureType.COVER_FRONT, desc="", data=cover))
    tags.save(path, v2_version=3)
