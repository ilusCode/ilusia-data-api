from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from app.api.dependencies import Data, Who
from app.api.http import CHANGES_LIMIT, answer, error, json_body
from app.services.permissions import can_save, permissions_of

router = APIRouter(prefix="/api", tags=["data"])


@router.get("/data")
async def read(data: Data, _: Who) -> Response:
    """Everything stored, in the order it was added, with the revision it was read at."""
    revision, content = await data.read()
    return answer({"revision": revision, "data": content})


@router.get("/revision")
async def revision(data: Data, _: Who) -> Response:
    """The current revision, which the Ilusia service sends first to each tab it notifies."""
    return answer({"revision": await data.revision()})


@router.post("/changes")
async def save(request: Request, data: Data, user: Who) -> Response:
    """
    Saves all the changes or none: `{revision, changes}`, where `revision` is the one the app had.
    Answers the new revision, 409 if the data changed since then, or 403 if the user's
    permissions do not allow changing what it changes.
    """
    body = await json_body(request, CHANGES_LIMIT)
    if not can_save(permissions_of(user), body.get("changes")):
        return JSONResponse(
            status_code=403,
            content={"error": "You are not allowed to do this.", "code": "not-allowed"},
        )
    new_revision = await data.save(user, body.get("revision"), body.get("changes"))
    if new_revision is None:
        return error(409, "The data changed.")
    return answer({"revision": new_revision})
