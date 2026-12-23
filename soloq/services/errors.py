"""Failures the user should read about, already in plain English."""

from __future__ import annotations


class OnlineError(Exception):
    """`code` is offline, youtube, not_found or invalid; `message` is ready to show."""

    def __init__(self, code: str, message: str, *, temporary: bool | None = None, limited: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        # Worth another automatic try. Being offline always is.
        self.temporary = code == "offline" if temporary is None else temporary
        # YouTube asks this network to slow down: trying again soon only makes it worse.
        self.limited = limited


class Stopped(Exception):
    """Work was interrupted on purpose: paused, cancelled or shutting down."""


def offline(service: str = "YouTube") -> OnlineError:
    return OnlineError("offline", f"SoloQ can't reach {service}. Check your internet connection and try again.")


def limited() -> OnlineError:
    return OnlineError("youtube", "YouTube is limiting requests from this network. Try again later.", limited=True)
