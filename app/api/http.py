"""What the routes share: reading requests and cookies, and answering, as the Node service does."""

from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from app.core import js

COOKIE = "ilusia_session"
MEGABYTE = 1024 * 1024
# The most a save can send, as in the Node service.
CHANGES_LIMIT = 15 * MEGABYTE


class InvalidRequestError(Exception):
    """The request is not valid; answered with 400 and this message."""


def error(status_code: int, message: str) -> JSONResponse:
    """Errors look like those of the Node service: `{"error": "..."}`."""
    return JSONResponse(status_code=status_code, content={"error": message})


def answer(content: Any, status_code: int = 200) -> Response:
    """JSON written as `JSON.stringify` writes it."""
    return Response(js.dumps(content), status_code=status_code, media_type="application/json")


def require_json(request: Request) -> None:
    """
    Only JSON is accepted. Other web pages cannot send this type without permission, and the
    service does not grant it.
    """
    kind = request.headers.get("content-type", "").split(";")[0].strip()
    if kind != "application/json":
        raise InvalidRequestError("The content type is not valid.")


async def json_body(request: Request, limit: int) -> dict[str, Any]:
    """The JSON object sent, as the Node service reads it."""
    require_json(request)
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > limit:
            raise InvalidRequestError("The content is too large.")
    try:
        # An empty body is not JSON either, as for `JSON.parse('')`.
        value = js.parse(bytes(data))
    except ValueError:
        raise InvalidRequestError("The content is not JSON.") from None
    # The Node service reads fields of whatever came, and finds none in a list or a number.
    return value if isinstance(value, dict) else {}


def read_cookie(request: Request) -> str | None:
    """The session token in a request's cookies, if any; the first one, as the Node service."""
    for part in request.headers.get("cookie", "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE:
            return value or None
    return None
