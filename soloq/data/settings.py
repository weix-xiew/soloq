"""User settings and saved player state, stored as JSON values."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..core.paths import default_music_dir
from .db import Database

QUALITIES = ("320", "v0", "256", "192", "128")
_MAX_LOOK = 200_000  # characters of JSON


class InvalidSetting(ValueError):
    pass


def _between(low: int, high: int):
    def check(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise InvalidSetting(f"Expected a number from {low} to {high}.")
        return int(value)

    return check


def _boolean(value: Any) -> bool:
    if not isinstance(value, bool):
        raise InvalidSetting("Expected true or false.")
    return value


def _quality(value: Any) -> str:
    if value not in QUALITIES:
        raise InvalidSetting("Unknown MP3 quality.")
    return value


def _look(kind: type) -> Any:
    """Appearance is defined and checked by the interface; here it only has to be JSON of a sane size."""

    def check(value: Any) -> Any:
        if not isinstance(value, kind):
            raise InvalidSetting("This isn't a valid appearance.")
        if len(json.dumps(value, ensure_ascii=False)) > _MAX_LOOK:
            raise InvalidSetting("This appearance is too large to save.")
        return value

    return check


def _folder(value: Any) -> str:
    path = Path(str(value or "")).expanduser()
    if not path.is_absolute():
        raise InvalidSetting("Choose a full folder path.")
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".soloq-write-test"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as error:
        raise InvalidSetting(f"SoloQ can't write to {path}.") from error
    return str(path)


class Settings:
    _VALIDATORS = {
        "music_dir": _folder,
        "mp3_quality": _quality,
        "parallel_downloads": _between(1, 4),
        "crossfade": _between(0, 12),
        "background_play": _boolean,
        "rights_ack": _boolean,
        "auto_update": _boolean,
        "theme": _look(dict),
        "themes": _look(list),
    }

    def __init__(self, db: Database) -> None:
        self._db = db
        self._defaults = {
            "music_dir": str(default_music_dir()),
            "mp3_quality": "320",
            "parallel_downloads": 2,
            "crossfade": 4,
            "background_play": True,
            "rights_ack": False,
            "auto_update": True,
            "theme": {},  # empty: the standard look
            "themes": [],  # the user's own presets
        }
        stored = {row["key"]: json.loads(row["value"]) for row in db.all("SELECT key, value FROM settings")}
        self._values = {**self._defaults, **{k: v for k, v in stored.items() if k in self._defaults}}
        self._private = {k: v for k, v in stored.items() if k not in self._defaults}

    def __getitem__(self, name: str) -> Any:
        return self._values[name]

    def public(self) -> dict[str, Any]:
        return dict(self._values)

    def check(self, name: str, value: Any) -> Any:
        """The value as it would be stored; raises InvalidSetting without changing anything."""
        return self._VALIDATORS[name](value)

    def update(self, changes: dict[str, Any]) -> dict[str, Any]:
        unknown = set(changes) - set(self._VALIDATORS)
        if unknown:
            raise InvalidSetting(f"Unknown setting: {', '.join(sorted(unknown))}.")
        checked = {name: self._VALIDATORS[name](value) for name, value in changes.items()}
        with self._db.transaction():
            for name, value in checked.items():
                self._store(name, value)
        self._values.update(checked)
        return self.public()

    # Values the UI does not edit directly: player state, window size.
    def private(self, name: str, default: Any = None) -> Any:
        return self._private.get(name, default)

    def set_private(self, name: str, value: Any) -> None:
        self._private[name] = value
        self._store(name, value)

    def _store(self, name: str, value: Any) -> None:
        self._db.run(
            "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (name, json.dumps(value, ensure_ascii=False)),
        )
