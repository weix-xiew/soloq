"""Stands in for the computer in the tests of the iPhone app: the real server with a small library made up here.

    python ios/ci/pc.py <folder>

Writes the link for the phone to <folder>/link.txt and what it knows about the songs to <folder>/state.json.
The melodies and lyrics are old enough to belong to everyone.
"""

from __future__ import annotations

import array
import io
import json
import math
import os
import subprocess
import sys
import time
import wave
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from soloq.api import phone
from soloq.core.events import EventHub
from soloq.data.db import Database
from soloq.data.history import History
from soloq.data.library import Library
from soloq.data.playlists import Playlists
from soloq.data.settings import Settings
from soloq.services.covers import Covers

RATE = 44100
SECONDS = 60
TIMES = 5  # every melody is repeated, so that no song ends while a slow machine is still looking at it
NOTES = {name: 261.63 * 2 ** (step / 12) for name, step in zip("C c D d E F f G g A a B".split(), range(12), strict=True)}

# title, artist, album, two colours, beat in seconds, melody as "note beats"
SONGS = [
    ("Jingle Bells", "James Pierpont", "Winter Songs", "#d8344f", "#f7b267", 0.32,
     "E1 E1 E2 E1 E1 E2 E1 G1 C1.5 D.5 E4 F1 F1 F1.5 F.5 F1 E1 E1 E.5 E.5 E1 D1 D1 E1 D2 G2"),
    ("Silent Night", "Franz Xaver Gruber", "Winter Songs", "#3d5af1", "#22d1ee", 0.55,
     "G1.5 A.5 G1 E3 G1.5 A.5 G1 E3 D2 D1 B3 C2 C1 G3"),
    ("Auld Lang Syne", "Robert Burns", "Winter Songs", "#11998e", "#c4e86b", 0.42,
     "G1 C1.5 C.5 C1 E1 D1.5 C.5 D1 E1 C1.5 C.5 E1 G1 A3 A1 G1.5 E.5 E1 C1 D1.5 C.5 D1"),
    ("Ode to Joy", "Ludwig van Beethoven", "Piano Evening", "#8e44ad", "#f39c6b", 0.38,
     "E1 E1 F1 G1 G1 F1 E1 D1 C1 C1 D1 E1 E1.5 D.5 D2"),
    ("Für Elise", "Ludwig van Beethoven", "Piano Evening", "#e2a03f", "#6b2737", 0.24,
     "E1 d1 E1 d1 E1 B1 D1 C1 A3 C1 E1 A1 B3 E1 g1 B1 C3"),
    ("Greensleeves", "Traditional", "Old Ballads", "#2f7d4f", "#d9c27e", 0.36,
     "A1 C2 D1 E1.5 f.5 E1 D2 B1 G1.5 A.5 B1 C2 A1 A1.5 g.5 A1 B2 g1 E3"),
    ("Scarborough Fair", "Traditional", "Old Ballads", "#b5533c", "#e8d5b5", 0.4,
     "D2 D1 A2 A1 E1.5 F.5 E1 D3 A1 C1 D1 C1 A1 B1 G1 A3"),
    ("Amazing Grace", "John Newton", None, "#c0496b", "#f6c1c7", 0.5,
     "G1 C2 E.5 C.5 E2 D1 C2 A1 G2 G1 C2 E.5 C.5 E2 D1 G3"),
]  # fmt: skip

LYRICS = {
    "Jingle Bells": [
        "Dashing through the snow", "In a one-horse open sleigh", "O'er the fields we go", "Laughing all the way",
        "Bells on bobtail ring", "Making spirits bright", "What fun it is to ride and sing", "A sleighing song tonight", "",
        "Jingle bells, jingle bells", "Jingle all the way", "Oh, what fun it is to ride", "In a one-horse open sleigh",
    ],
    "Amazing Grace": [
        "Amazing grace, how sweet the sound", "That saved a wretch like me", "I once was lost, but now am found", "Was blind, but now I see",
    ],
}  # fmt: skip


def sound(beat: float, melody: str) -> bytes:
    """A plucked melody over a soft bass, repeated until the song is long enough."""
    known: dict[tuple[float, int], array.array] = {}

    def note(pitch: float, length: int) -> array.array:
        if (pitch, length) not in known:
            turn = 2 * math.pi * pitch / RATE
            known[pitch, length] = array.array("f", (
                math.exp(-2.6 * i / RATE) * (math.sin(turn * i) + 0.5 * math.sin(2 * turn * i) + 0.3 * math.sin(3 * turn * i) + 0.2 * math.sin(6 * turn * i))
                + 0.55 * math.exp(-1.2 * i / RATE) * math.sin(turn * i / 4)
                for i in range(length)
            ))  # fmt: skip
        return known[pitch, length]

    data = array.array("h")
    parts = [(NOTES[part[0]] * (2 if part[0] in "C" else 1), int(float(part[1:]) * beat * RATE)) for part in melody.split()]
    while len(data) < SECONDS * RATE:
        for pitch, length in parts:
            data.extend(int(9000 * value) for value in note(pitch, length))
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setparams((1, 2, RATE, 0, "NONE", ""))
        file.writeframes(data[: SECONDS * RATE].tobytes())
    return out.getvalue()


def cover(first: str, second: str, seed: int) -> bytes:
    """Overlapping circles in two colours."""
    image = Image.new("RGB", (720, 720), first)
    canvas = ImageDraw.Draw(image, "RGBA")
    red, green, blue = (int(second[i : i + 2], 16) for i in (1, 3, 5))
    for i in range(6):
        x, y, r = 110 + (seed * 137 + i * 191) % 500, 110 + (seed * 71 + i * 233) % 500, 300 - i * 38
        canvas.ellipse((x - r, y - r, x + r, y + r), fill=(red, green, blue, 46 + i * 24))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


class KnownLyrics:
    def get(self, video_id: str, title: str, artists: list[str], duration: float) -> dict:
        lines = LYRICS.get(title)
        if not lines:
            return {"synced": False, "exact": None, "lines": [], "source": None}
        step, lines = 3.2, [*lines, ""] * TIMES
        return {"synced": True, "exact": False, "lines": [[1 + i * step, line, None, None] for i, line in enumerate(lines)], "source": "public domain"}


def main() -> None:
    root = Path(sys.argv[1]).resolve()
    (root / "covers").mkdir(parents=True, exist_ok=True)
    db = Database(root / "library.db")
    services = SimpleNamespace(
        db=db, settings=Settings(db), library=Library(db), playlists=Playlists(db), history=History(db),
        events=EventHub(), covers=Covers(root / "covers"), lyrics=KnownLyrics(),
    )  # fmt: skip
    ids = []
    for number, (title, artist, album, first, second, beat, melody) in enumerate(SONGS):
        path = root / f"{number}.mp3"
        command = [os.environ.get("FFMPEG", "ffmpeg"), "-loglevel", "error", "-y", "-i", "-", "-af", f"aloop={TIMES - 1}:{SECONDS * RATE}", "-b:a", "192k", str(path)]
        subprocess.run(command, input=sound(beat, melody), check=True)
        picture, color = services.covers.save(cover(first, second, number))
        meta = {
            "videoId": f"soloqdemo{number:02d}", "title": title, "artists": [{"name": artist, "id": None}], "duration": SECONDS * TIMES,
            "album": {"name": album, "id": None} if album else None, "year": 1857 + number, "trackNo": number + 1,
        }  # fmt: skip
        ids.append(services.library.add(meta, path=path, size=path.stat().st_size, quality="192", cover=picture, color=color))
    for name, songs in {"Christmas": ids[:3], "Late evening": ids[3:7], "Everything": ids}.items():
        services.playlists.add(services.playlists.create(name), songs)
    services.library.set_liked([ids[3], ids[7]], True)
    for id in ids[2:6]:
        services.history.record(id)

    phone.EVERYWHERE = "127.0.0.1"  # the simulator runs on the same computer
    phone.addresses = lambda: ["127.0.0.1"]
    link = phone.PhoneLink(services)
    link.turn_on()
    (root / "link.txt").write_text(link.status()["link"])
    print("Ready", flush=True)
    while True:
        tracks = [{key: t[key] for key in ("title", "liked", "plays")} for t in services.library.tracks()]
        (root / "state.json").write_text(json.dumps(tracks, ensure_ascii=False, indent=1), "utf-8")
        time.sleep(1)


if __name__ == "__main__":
    main()
