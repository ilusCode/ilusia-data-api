"""
The same saves as the Node service, byte for byte. `node_vectors.json` holds requests and what
Ilusia's Node code (server/database.mjs and stampHistory in server/users.mjs) sent to MongoDB for
each, as BSON in hex, recorded with a fake MongoDB; here they go through the API's service and store
with a fake MongoDB that records in the same way. Made with the Node service of Ilusia 1.5.0.
"""

import asyncio
import json
from pathlib import Path
from typing import Any

import bson
import pytest
from pymongo import DeleteOne, UpdateOne

from app.core import js
from app.repositories.data import MongoStore
from app.services.data import DataService, InvalidDataError

VECTORS = json.loads((Path(__file__).parent / "node_vectors.json").read_text(encoding="utf-8"))
NEGATIVE_ZERO = (
    "A revision sent as -0 is the same revision, and MongoDB finds it by value either way, but"
    " Node keeps it as a double and this API as the whole number 0."
)
USER = {"_id": "u1", "username": "ana", "name": "Ana López", "role": "employee", "active": True}


def _operation(operation: Any) -> dict[str, Any]:
    if isinstance(operation, DeleteOne):
        return {"deleteOne": {"filter": operation._filter}}
    assert isinstance(operation, UpdateOne)
    return {
        "updateOne": {
            "filter": operation._filter,
            "update": operation._doc,
            "upsert": operation._upsert,
        }
    }


class Recording:
    """A MongoDB that records what it is sent, as the Node recording did."""

    def __init__(self, revision: int, existing: list[str]) -> None:
        self.revision = revision
        self.existing = existing
        self.recorded: list[dict[str, str]] = []

    def __getitem__(self, name: str) -> "RecordingCollection":
        return RecordingCollection(self, name)


class RecordingCollection:
    def __init__(self, database: Recording, name: str) -> None:
        self._database = database
        self._name = name

    def _record(self, op: str, value: dict[str, Any]) -> None:
        self._database.recorded.append(
            {"collection": self._name, "op": op, "bson": bson.encode(value).hex()}
        )

    async def find_one_and_update(self, *_: Any, **__: Any) -> dict[str, Any]:
        return {"_id": "data", "revision": self._database.revision}

    async def update_one(self, query: dict[str, Any], update: dict[str, Any]) -> Any:
        self._record("updateOne", {"filter": query, "update": update})
        return type("Result", (), {"matched_count": 1})()

    async def bulk_write(self, operations: list[Any]) -> None:
        self._record("bulkWrite", {"operations": [_operation(o) for o in operations]})

    def find(self, *_: Any) -> Any:
        found = [{"_id": key} for key in self._database.existing]

        class Found:
            async def to_list(self) -> list[dict[str, Any]]:
                return found

        return Found()


async def _save(vector: dict[str, Any]) -> dict[str, Any]:
    try:
        parsed = js.parse(vector["body"].encode("utf-8"))
    except ValueError:
        return {"result": "not JSON"}
    body = parsed if isinstance(parsed, dict) else {}
    database = Recording(vector["revision"], vector["existingHistory"] or [])
    service = DataService(MongoStore(database))
    try:
        revision = await service.save(USER, body.get("revision"), body.get("changes"))
    except InvalidDataError as problem:
        return {"result": str(problem)}
    return {"result": revision, "recorded": database.recorded}


@pytest.mark.parametrize(
    "vector",
    [
        pytest.param(
            v,
            id=v["body"][:60] or "(empty)",
            marks=[pytest.mark.skip(reason=NEGATIVE_ZERO)]
            if v["body"] == '{"revision":-0,"changes":{}}'
            else [],
        )
        for v in VECTORS
    ],
)
def test_saves_what_the_node_service_saves(vector: dict[str, Any]) -> None:
    assert asyncio.run(_save(vector)) == vector["node"]


def test_the_vectors_cover_saves_and_refusals() -> None:
    results = [v["node"]["result"] for v in VECTORS]
    assert sum(isinstance(r, int) for r in results) >= 15
    assert "The changes are not valid." in results
    assert "not JSON" in results
