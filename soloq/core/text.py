"""Title and name normalisation: used for duplicate detection, metadata and file names."""

from __future__ import annotations

import re
import unicodedata

# Bracketed noise that does not change which recording it is.
_NOISE = re.compile(
    r"\s*[\(\[\{][^\)\]\}]*\b("
    r"official|video|audio|lyrics?|lyric|visuali[sz]er|clip|hd|hq|4k|mv|m/v|"
    r"explicit|full album|oficial|oficiálne|videoklip|prod\.?"
    r")\b[^\)\]\}]*[\)\]\}]",
    re.IGNORECASE,
)
# Bracketed text that does change the recording must survive the filter above.
_VERSION = re.compile(
    r"\b(live|remix|acoustic|cover|instrumental|karaoke|sped|slowed|nightcore|hardstyle|frenchcore|demo|edit|mix|version|remaster(?:ed)?)\b",
    re.IGNORECASE,
)
_FEAT = re.compile(r"\s*[\(\[]?\b(?:feat\.?|ft\.?|featuring)\s+[^\)\]]+[\)\]]?", re.IGNORECASE)
_REMASTER = re.compile(r"\s*[-–(\[]\s*(?:\d{4}\s+)?remaster(?:ed)?(?:\s+\d{4})?(?:\s+version)?\s*[\)\]]?\s*$", re.IGNORECASE)
_DASH = re.compile(r"\s+[-–—|]\s+")
_TOPIC = re.compile(r"\s+-\s+Topic$", re.IGNORECASE)
_VEVO = re.compile(r"VEVO$")
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"{p}{n}" for p in ("COM", "LPT") for n in range(1, 10))}


def clean_title(title: str) -> str:
    """Drop "(Official Video)" style suffixes, keep "(Live)" and "(X Remix)"."""

    def replace(match: re.Match[str]) -> str:
        return match.group(0) if _VERSION.search(match.group(0)) else ""

    cleaned = _NOISE.sub(replace, title)
    return re.sub(r"\s{2,}", " ", cleaned).strip(" -–—|") or title.strip()


def plain_title(title: str) -> str:
    """Only the name of the song, in ordinary letters: no brackets, guests or fancy fonts."""
    title = unicodedata.normalize("NFKC", title)
    bare = _FEAT.sub("", re.sub(r"\s*[\(\[\{][^\)\]\}]*[\)\]\}]", " ", title))
    return re.sub(r"\s{2,}", " ", bare).strip(" -–—|") or title.strip()


def is_version(title: str) -> bool:
    """Another take on a song, so its words fit but their times don't."""
    return bool(_VERSION.search(unicodedata.normalize("NFKC", title)))


def clean_channel(name: str) -> str:
    name = _TOPIC.sub("", name).strip()
    stripped = _VEVO.sub("", name).strip()
    if stripped and stripped != name:
        # "KendrickLamarVEVO" -> "Kendrick Lamar"
        return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stripped)
    return name


def split_video_title(title: str, channel: str) -> tuple[str, str]:
    """Guess (artist, title) from a plain YouTube video title."""
    cleaned = clean_title(title)
    parts = _DASH.split(cleaned, maxsplit=1)
    if len(parts) == 2 and all(p.strip() for p in parts):
        return parts[0].strip(" \"'"), parts[1].strip(" \"'")
    return clean_channel(channel), cleaned


def key(value: str) -> str:
    """Accent-, case- and punctuation-insensitive form of a name."""
    folded = unicodedata.normalize("NFKD", value or "").casefold()
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    folded = folded.replace("&", " and ")
    return re.sub(r"[\W_]+", " ", folded).strip()


def song_key(title: str, artist: str) -> str:
    """Identity of a song across its audio, video and lyric uploads."""
    title = _REMASTER.sub("", _FEAT.sub("", clean_title(title)))
    title_key = key(title) or (title or "").strip().casefold()
    return f"{title_key}|{key(artist) or (artist or '').strip().casefold()}"


def file_name(value: str, fallback: str = "Unknown", limit: int = 110) -> str:
    """A name that Windows accepts as a file or folder."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", value or "")
    name = re.sub(r"\s+", " ", name).strip(" .")[:limit].strip(" .")
    if not name:
        return fallback
    return f"{name}_" if name.split(".")[0].upper() in _RESERVED else name
