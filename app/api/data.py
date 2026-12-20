from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from app.api.dependencies import Data, Who
from app.api.http import CHANGES_LIMIT, answer, error, json_body
from app.services.data import revision_of
from app.services.permissions import (
    can,
    can_change_products,
    can_save,
    permissions_of,
    readable_data,
)

router = APIRouter(prefix="/api", tags=["data"])


def not_allowed() -> JSONResponse:
    """403: the user's permissions do not allow it."""
    return JSONResponse(
        status_code=403,
        content={"error": "You are not allowed to do this.", "code": "not-allowed"},
    )


@router.get("/data")
async def read(data: Data, user: Who) -> Response:
    """
    What is stored, in the order it was added, with the revision it was read at: only the
    collections of the sections the user may see.
    """
    revision, content = await data.read()
    return answer({"revision": revision, "data": readable_data(permissions_of(user), content)})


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
    permissions = permissions_of(user)
    changes = body.get("changes")
    if not can_save(permissions, changes):
        return not_allowed()
    # Who sells changes only the stock of the products; it is checked against the stored ones,
    # read at the revision the app had. A save made since then changes the revision, so this one
    # is refused with 409 and the checked products are the ones it would change.
    products = changes.get("products") if isinstance(changes, dict) else None
    saved = products.get("save") if isinstance(products, dict) else None
    if isinstance(saved, list) and not can(permissions, "inventory", "edit"):
        keys = [d["id"] for d in saved if isinstance(d, dict) and isinstance(d.get("id"), str)]
        revision, current = await data.documents("products", keys)
        # Older data in the app is a conflict, as in any save: the app reads it again and retries.
        if revision_of(body.get("revision")) != revision:
            return error(409, "The data changed.")
        if not can_change_products(permissions, saved, current):
            return not_allowed()
    new_revision = await data.save(user, body.get("revision"), body.get("changes"))
    if new_revision is None:
        return error(409, "The data changed.")
    return answer({"revision": new_revision})
