"""Errors a handler may raise; `message` is shown to the user."""

from __future__ import annotations

STATUS = {
    "invalid": 400,
    "not_found": 404,
    "rights_required": 409,
    "internal": 500,
    "youtube": 502,
    "offline": 503,
}


class ApiError(Exception):
    def __init__(self, code: str, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status or STATUS[code]
