"""
The store's data: reading it, and saving the app's changes with the rules of the Node service
(ilusia_sales_manager/server/database.mjs and the history rule of server/users.mjs).
"""

import asyncio
import base64
import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from app.core.js import MAX_SAFE_INTEGER, at, truthy
from app.repositories.data import COLLECTIONS, Changes, Data, Document, Store


class InvalidDataError(Exception):
    """The changes sent are not valid; answered with 400."""


def token_hash(token: str) -> str:
    """How the sessions are stored: the SHA-256 of the token, in base64url without padding."""
    digest = hashlib.sha256(token.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _is_key(value: Any) -> bool:
    return isinstance(value, str) and value != ""


def revision_of(value: Any) -> int | None:
    """The revision, if it is a whole number from 0 up, as `Number.isSafeInteger` takes it."""
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, int) and 0 <= value <= MAX_SAFE_INTEGER:
        return value
    return None


def validate(revision: Any, changes: Any) -> tuple[int, Changes]:
    """The revision and the changes, if they are valid; `InvalidDataError` otherwise."""
    number = revision_of(revision)
    valid = (
        number is not None
        and isinstance(changes, dict)
        and all(
            name in COLLECTIONS
            and isinstance(change, dict)
            and isinstance(change.get("save"), list)
            and isinstance(change.get("remove"), list)
            and all(_is_key(key) for key in change["remove"])
            and all(
                isinstance(document, dict) and _is_key(document.get(COLLECTIONS[name]))
                for document in change["save"]
            )
            for name, change in changes.items()
        )
    )
    if not valid or number is None:
        raise InvalidDataError("The changes are not valid.")
    return number, changes


def stamp_history(changes: Any, user: Document, existing: set[str]) -> Any:
    """
    Prepares the history entries of a save: the history only grows. New entries get who saved
    them, by name and user name, whatever the screen sent; entries that already exist are left as
    they are, and none is removed. So nobody can change or erase what was recorded.
    """
    history = changes.get("history") if isinstance(changes, dict) else None
    if not isinstance(history, dict) or not isinstance(history.get("save"), list):
        return changes
    save: list[Any] = []
    orders: list[Any] = []
    for index, entry in enumerate(history["save"]):
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            save.append(entry)
            orders.append(at(history.get("orders"), index))
            continue
        if entry["id"] in existing:
            continue
        rest = {key: value for key, value in entry.items() if key not in ("user", "username")}
        save.append({**rest, "user": user.get("name"), "username": user.get("username")})
        orders.append(at(history.get("orders"), index))
    stamped = {**history, "save": save, "remove": []}
    if truthy(history.get("orders")):
        stamped["orders"] = orders
    else:
        stamped.pop("orders", None)
    return {**changes, "history": stamped}


def history_ids(changes: Any) -> list[str]:
    """The ids of the history entries a save sends."""
    history = changes.get("history") if isinstance(changes, dict) else None
    entries = history.get("save") if isinstance(history, dict) else None
    if not isinstance(entries, list):
        return []
    return [e["id"] for e in entries if isinstance(e, dict) and isinstance(e.get("id"), str)]


class DataService:
    def __init__(self, store: Store, now: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self._store = store
        self._now = now
        # Reading and saving run one at a time, as in the Node service, so they never overlap.
        self._lock = asyncio.Lock()

    async def user(self, token: str | None) -> Document | None:
        """Who is signed in with that session token, if anyone."""
        if not token:
            return None
        return await self._store.session_user(token_hash(token), self._now())

    async def read(self) -> tuple[int, Data]:
        async with self._lock:
            return await self._store.read()

    async def revision(self) -> int:
        async with self._lock:
            return await self._store.revision()

    async def documents(self, name: str, keys: list[str]) -> tuple[int, list[Document]]:
        """
        The documents of `name` with those keys, once any save left halfway is finished, with the
        revision they were read at.
        """
        async with self._lock:
            revision = await self._store.revision()
            return revision, await self._store.documents(name, keys)

    async def save(self, user: Document, revision: Any, changes: Any) -> int | None:
        """The new revision; `None` if the data changed since the revision the app had."""
        stamped = stamp_history(
            changes, user, await self._store.existing_history(history_ids(changes))
        )
        number, valid = validate(revision, stamped)
        async with self._lock:
            return await self._store.save(number, valid)

    async def ping(self) -> None:
        await self._store.ping()
