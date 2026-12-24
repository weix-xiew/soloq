from pathlib import Path

__version__ = "1.5.0"


def _repository() -> str:
    try:
        return Path(__file__).with_name("repository.txt").read_text("utf-8").strip()
    except OSError:
        return ""


# "owner/name" on GitHub, written by tools/build.ps1. SoloQ looks there for new versions of itself; without it, it doesn't look.
REPOSITORY = _repository()
