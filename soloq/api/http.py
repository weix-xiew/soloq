"""Turns plain functions into JSON endpoints that run in the thread pool."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from ..data.settings import InvalidSetting
from ..services.errors import OnlineError
from .errors import STATUS, ApiError

MAX_BODY = 15 * 1024 * 1024
MAX_ID = 2**63 - 1

log = logging.getLogger("soloq.api")


@dataclass(frozen=True, slots=True)
class Call:
    """What a handler gets to see of a request."""

    params: Mapping[str, Any]
    query: Mapping[str, str]
    headers: Mapping[str, str]
    body: Any = None  # parsed JSON, or bytes on a raw route

    @property
    def id(self) -> int:
        return self.params["id"]


Handler = Callable[[Call], Any]


def route(method: str, path: str, handler: Handler, *, raw: bool = False) -> Route:
    """An endpoint around `handler`, which returns JSON data, None for `{}`, or a finished Response."""

    def work(request: Request, data: bytes) -> Response:
        if request.path_params.get("id") is not None and _too_large(request.path_params["id"]):
            raise ApiError("not_found", "There is nothing with this id.")
        body = data if raw or method in ("GET", "DELETE") else _parse(data)
        result = handler(Call(request.path_params, request.query_params, request.headers, body))
        return result if isinstance(result, Response) else json_response({} if result is None else result)

    async def endpoint(request: Request) -> Response:
        try:
            data = b"" if method == "GET" else await _read(request)
            return await run_in_threadpool(work, request, data)
        except ClientDisconnect:
            return Response(status_code=400)
        except Exception as error:
            return error_response(error)

    return Route(path, endpoint, methods=[method])


def json_response(data: Any, status: int = 200) -> Response:
    return JSONResponse(data, status, {"Cache-Control": "no-store"})


def error_response(error: Exception) -> Response:
    """The contract's error JSON; the details of unexpected errors only go to the log."""
    if isinstance(error, ApiError):
        code, message, status = error.code, error.message, error.status
    elif isinstance(error, OnlineError):
        code, message, status = error.code, error.message, STATUS[error.code]
    elif isinstance(error, InvalidSetting):
        code, message, status = "invalid", str(error), 400
    elif isinstance(error, HTTPException):  # raised by the router
        status = error.status_code
        code, message = ("not_found", "There is nothing at this address.") if status == 404 else ("invalid", error.detail)
    else:
        log.error("Unexpected error in a request", exc_info=error)
        code, message, status = "internal", "Something went wrong in SoloQ. Try again, or restart the app.", 500
    return json_response({"error": code, "message": message}, status)


async def _read(request: Request) -> bytes:
    """Read the body. Too large ones are read to the end but not kept, so that the answer gets through."""
    data, size = bytearray(), 0
    async for chunk in request.stream():
        size += len(chunk)
        if size <= MAX_BODY:
            data += chunk
    if size > MAX_BODY:
        raise ApiError("invalid", f"That is too large. The limit is {MAX_BODY // 1024**2} MB.", 413)
    return bytes(data)


def _parse(data: bytes) -> Any:
    if not data:
        return None
    try:
        return json.loads(data, parse_constant=_no_constant)
    except (ValueError, RecursionError) as error:
        raise ApiError("invalid", "The request is not valid JSON.") from error


def _no_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def _too_large(value: Any) -> bool:
    return isinstance(value, int) and value > MAX_ID
