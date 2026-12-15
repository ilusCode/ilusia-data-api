"""
A MongoDB in memory, with only what the API uses, so the tests run the real store code without a
database. Updates follow MongoDB's rules for the pipeline the store sends.
"""

import copy
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import DeleteOne, UpdateOne

from app.core.config import Settings
from app.main import create_app
from app.repositories.data import MongoStore
from app.services.data import token_hash

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


def _matches(document: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, wanted in query.items():
        if isinstance(wanted, dict) and "$in" in wanted:
            if document.get(key) not in wanted["$in"]:
                return False
        elif key not in document or document[key] != wanted:
            return False
    return True


def _project(document: dict[str, Any], projection: dict[str, int] | None) -> dict[str, Any]:
    if not projection:
        return copy.deepcopy(document)
    if any(projection.values()):
        return {key: copy.deepcopy(document[key]) for key in projection if key in document}
    return {k: copy.deepcopy(v) for k, v in document.items() if k not in projection}


def _rank(value: Any) -> tuple[int, Any]:
    """MongoDB's order of values of different types: nothing, numbers, strings, objects, ..."""
    if value is None:
        return (0, 0)
    if isinstance(value, bool):
        return (8, value)
    if isinstance(value, int | float):
        return (1, value)
    if isinstance(value, str):
        return (2, value)
    return (3, str(value))


class Cursor:
    def __init__(self, found: list[dict[str, Any]], projection: dict[str, int] | None) -> None:
        self._found = found
        self._projection = projection

    def sort(self, key: str, direction: int) -> "Cursor":
        self._found.sort(key=lambda d: _rank(d.get(key)), reverse=direction < 0)
        return self

    async def to_list(self) -> list[dict[str, Any]]:
        return [_project(d, self._projection) for d in self._found]


class Collection:
    def __init__(self) -> None:
        self.documents: dict[Any, dict[str, Any]] = {}
        # Makes the next bulk write stop halfway, as if the service stopped.
        self.fail_next_write = False

    def find(self, query: dict[str, Any], projection: dict[str, int] | None = None) -> Cursor:
        return Cursor([d for d in self.documents.values() if _matches(d, query)], projection)

    async def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        for document in self.documents.values():
            if _matches(document, query):
                return copy.deepcopy(document)
        return None

    async def find_one_and_update(self, query, update, upsert, return_document):
        document = await self.find_one(query)
        if document is None and upsert:
            document = {**query, **update.get("$setOnInsert", {})}
            self.documents[document["_id"]] = document
        return copy.deepcopy(self.documents[document["_id"]])

    async def update_one(self, query: dict[str, Any], update: dict[str, Any]) -> Any:
        for key, document in self.documents.items():
            if _matches(document, query):
                document.update(copy.deepcopy(update.get("$set", {})))
                for name in update.get("$unset", {}):
                    document.pop(name, None)
                self.documents[key] = document
                return SimpleNamespace(matched_count=1)
        return SimpleNamespace(matched_count=0)

    async def bulk_write(self, operations: list[Any]) -> None:
        for index, operation in enumerate(operations):
            if self.fail_next_write and index == len(operations) // 2:
                self.fail_next_write = False
                raise RuntimeError("Stopped halfway.")
            if isinstance(operation, DeleteOne):
                self.documents.pop(operation._filter["_id"], None)
            elif isinstance(operation, UpdateOne):
                self._replace(operation._filter["_id"], operation._doc, operation._upsert)

    def _replace(self, key: Any, pipeline: list[dict[str, Any]], upsert: bool) -> None:
        assert upsert
        [stage] = pipeline
        literal, extra = stage["$replaceWith"]["$mergeObjects"]
        current = self.documents.get(key)
        order = extra["order"]
        if isinstance(order, dict) and "$ifNull" in order:
            field, fallback = order["$ifNull"]
            assert field == "$order"
            order = (
                current.get("order") if current and current.get("order") is not None else fallback
            )
        # `$mergeObjects`: the document sent, then its `_id` and `order`.
        document = {**copy.deepcopy(literal["$literal"]), "_id": extra["_id"]["$literal"]}
        document["order"] = order
        self.documents[key] = document


class Database:
    """The database: collections by name, created on first use."""

    def __init__(self) -> None:
        self.collections: dict[str, Collection] = {}
        self.client = SimpleNamespace(admin=SimpleNamespace(command=self._command))
        self.reachable = True

    async def _command(self, name: str) -> dict[str, int]:
        if not self.reachable:
            from pymongo.errors import ServerSelectionTimeoutError

            raise ServerSelectionTimeoutError("No server.")
        return {"ok": 1}

    def __getitem__(self, name: str) -> Collection:
        return self.collections.setdefault(name, Collection())


@pytest.fixture
def database() -> Database:
    return Database()


@pytest.fixture
def store(database: Database) -> MongoStore:
    return MongoStore(database)


def settings(**values: Any) -> Settings:
    return Settings(_env_file=None, _secrets_dir=None, **values)


def add_session(
    database: Database,
    token: str,
    *,
    name: str = "Ana",
    username: str = "ana",
    active: bool = True,
    expires: datetime | None = None,
    permissions: dict[str, str] | None = None,
) -> None:
    """A user with a session, as the sign-in API leaves them."""
    user_id = f"id-{username}"
    database["users"].documents[user_id] = {
        "_id": user_id,
        "username": username,
        "name": name,
        "role": "employee",
        "active": active,
        **({} if permissions is None else {"permissions": permissions}),
    }
    database["sessions"].documents[token_hash(token)] = {
        "_id": token_hash(token),
        "userId": user_id,
        "expiresAt": expires or datetime.now(UTC) + timedelta(days=1),
    }


@pytest.fixture
def client(store: MongoStore) -> Iterator[TestClient]:
    with TestClient(create_app(settings(), store), base_url="http://127.0.0.1:4340") as test:
        yield test
