from fastapi import APIRouter, Request
from fastapi.responses import Response

from app.api.dependencies import Data, Who
from app.api.http import CHANGES_LIMIT, answer, error, json_body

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
    Answers the new revision, or 409 if the data changed since then.
    """
    body = await json_body(request, CHANGES_LIMIT)
    new_revision = await data.save(user, body.get("revision"), body.get("changes"))
    if new_revision is None:
        return error(409, "The data changed.")
    return answer({"revision": new_revision})
