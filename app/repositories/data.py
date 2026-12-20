"""
Ilusia's data in MongoDB, read and written with the same rules as the Node service
(ilusia_sales_manager/server/database.mjs), so both can work on it at the same time, and so can the
backups API.

The `state` document holds the revision, which goes up by one with every save. A save first records
its changes as `pending`, together with the new revision, only if the revision is still the one the
app had; then it applies them and removes `pending`. If a save stops halfway, whoever comes next
finishes it: applying the same changes twice leaves the same result.
"""

from datetime import datetime
from typing import Any, Protocol

from pymongo import DeleteOne, ReturnDocument, UpdateOne

from app.core.js import at, number

# The app's collections and the field that identifies each document, in the Node service's order.
COLLECTIONS = {
    "products": "id",
    "categories": "name",
    "sales": "id",
    "customers": "id",
    "discounts": "id",
    "history": "id",
    "images": "id",
    "expenses": "id",
    "cashCuts": "id",
    "purchases": "id",
    "orders": "id",
}

type Document = dict[str, Any]
type Data = dict[str, list[Document]]
type Changes = dict[str, dict[str, Any]]


class Store(Protocol):
    """What the service needs from the database; the tests give one in memory."""

    async def read(self) -> tuple[int, Data]: ...

    async def revision(self) -> int: ...

    async def save(self, revision: int, changes: Changes) -> int | None: ...

    async def existing_history(self, ids: list[str]) -> set[str]: ...

    async def documents(self, name: str, keys: list[str]) -> list[Document]: ...

    async def session_user(self, token_hash: str, now: datetime) -> Document | None: ...

    async def ping(self) -> None: ...


def write_operations(changes: Changes, revision: int) -> dict[str, list[Any]]:
    """The writes for each collection, as the Node service makes them."""
    position = 0
    operations: dict[str, list[Any]] = {}
    for name, change in changes.items():
        saves = []
        for index, document in enumerate(change["save"]):
            key = document[COLLECTIONS[name]]
            # `order` keeps the position in which it was added, even if it is updated later.
            added = {"$ifNull": ["$order", number(revision * 100_000 + position)]}
            position += 1
            given = at(change.get("orders"), index)
            order = added if given is None else given
            new_document = [{"$literal": document}, {"_id": {"$literal": key}, "order": order}]
            saves.append(
                UpdateOne(
                    {"_id": key},
                    [{"$replaceWith": {"$mergeObjects": new_document}}],
                    upsert=True,
                )
            )
        removes = [DeleteOne({"_id": key}) for key in change["remove"]]
        if removes or saves:
            operations[name] = removes + saves
    return operations


class MongoStore:
    def __init__(self, database: Any) -> None:
        self._database = database

    def _collection(self, name: str) -> Any:
        return self._database[name]

    async def _prepare(self) -> int:
        """Finishes saving anything left halfway and returns the current revision."""
        state = await self._collection("state").find_one_and_update(
            {"_id": "data"},
            {"$setOnInsert": {"revision": 0}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        if state.get("pending") is not None:
            await self._apply(state["pending"], state["revision"])
        return state["revision"]

    async def _apply(self, changes: Changes, revision: int) -> None:
        """Safe to run again if it gets interrupted."""
        for name, operations in write_operations(changes, revision).items():
            await self._collection(name).bulk_write(operations)
        await self._collection("state").update_one(
            {"_id": "data", "revision": number(revision)}, {"$unset": {"pending": ""}}
        )

    async def read(self) -> tuple[int, Data]:
        """Everything stored, in the order it was added."""
        revision = await self._prepare()
        data = {
            name: await self._collection(name)
            .find({}, {"_id": 0, "order": 0})
            .sort("order", 1)
            .to_list()
            for name in COLLECTIONS
        }
        return revision, data

    async def revision(self) -> int:
        return await self._prepare()

    async def save(self, revision: int, changes: Changes) -> int | None:
        """Saves all the changes or none; `None` if the data changed since that revision."""
        await self._prepare()
        # They are first recorded as pending: if something fails halfway, `_prepare` finishes them.
        result = await self._collection("state").update_one(
            {"_id": "data", "revision": number(revision)},
            {"$set": {"pending": changes, "revision": number(revision + 1)}},
        )
        if not result.matched_count:
            return None
        await self._apply(changes, revision + 1)
        return revision + 1

    async def existing_history(self, ids: list[str]) -> set[str]:
        """The ids of those history entries that already exist."""
        if not ids:
            return set()
        found = self._collection("history").find({"_id": {"$in": ids}}, {"_id": 1})
        return {entry["_id"] for entry in await found.to_list()}

    async def documents(self, name: str, keys: list[str]) -> list[Document]:
        """The documents of `name` with those keys, as the app has them."""
        if name not in COLLECTIONS or not keys:
            return []
        found = self._collection(name).find({"_id": {"$in": keys}}, {"_id": 0, "order": 0})
        return await found.to_list()

    async def session_user(self, token_hash: str, now: datetime) -> Document | None:
        """
        The user of a session, read from the collections of the sign-in API, if it has not expired
        and the user is still active.
        """
        session = await self._collection("sessions").find_one({"_id": token_hash})
        if session is None:
            return None
        expires = session.get("expiresAt")
        # As in Node, where a session without an end never compares as ended.
        if isinstance(expires, datetime) and expires <= now:
            return None
        return await self._collection("users").find_one(
            {"_id": session.get("userId"), "active": True}
        )

    async def ping(self) -> None:
        await self._database.client.admin.command("ping")
