from typing import Annotated, Any

from fastapi import Depends, Request

from app.api.http import read_cookie
from app.services.data import DataService


class SignedOutError(Exception):
    """No valid session: answered with 401."""


def get_data(request: Request) -> DataService:
    """The service created when the API started."""
    return request.app.state.data


Data = Annotated[DataService, Depends(get_data)]


async def signed_in(request: Request, data: Data) -> dict[str, Any]:
    """
    Who is signed in with the request's cookie. The Ilusia service checks it too, but the data is
    only served to a session this API has checked itself.
    """
    user = await data.user(read_cookie(request))
    if user is None:
        raise SignedOutError
    return user


Who = Annotated[dict[str, Any], Depends(signed_in)]
