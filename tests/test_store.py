import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.repositories.data import COLLECTIONS, MongoStore
from tests.conftest import Database


def run(coroutine):
    return asyncio.run(coroutine)


def test_starts_empty_at_revision_zero(store: MongoStore) -> None:
    revision, data = run(store.read())
    assert revision == 0
    assert data == {name: [] for name in COLLECTIONS}


def test_saves_and_reads_in_the_order_added_without_its_own_fields(store: MongoStore) -> None:
    changes = {"products": {"save": [{"id": "b", "n": 1}, {"id": "a", "n": 2}], "remove": []}}
    assert run(store.save(0, changes)) == 1
    revision, data = run(store.read())
    assert revision == 1
    assert data["products"] == [{"id": "b", "n": 1}, {"id": "a", "n": 2}]


def test_an_update_keeps_the_place_and_a_new_one_goes_last(store: MongoStore) -> None:
    run(store.save(0, {"products": {"save": [{"id": "a"}, {"id": "b"}], "remove": []}}))
    run(store.save(1, {"products": {"save": [{"id": "c"}, {"id": "a", "n": 9}], "remove": []}}))
    _, data = run(store.read())
    assert data["products"] == [{"id": "a", "n": 9}, {"id": "b"}, {"id": "c"}]


def test_takes_the_places_given_and_removes(store: MongoStore, database: Database) -> None:
    run(store.save(0, {"categories": {"save": [{"name": "x"}, {"name": "y"}], "remove": []}}))
    changes = {"categories": {"save": [{"name": "z"}], "remove": ["x"], "orders": [-1]}}
    run(store.save(1, changes))
    _, data = run(store.read())
    assert data["categories"] == [{"name": "z"}, {"name": "y"}]
    assert database["categories"].documents["z"]["order"] == -1


def test_saves_nothing_if_the_data_changed_since(store: MongoStore) -> None:
    run(store.save(0, {"products": {"save": [{"id": "a"}], "remove": []}}))
    assert run(store.save(0, {"products": {"save": [{"id": "b"}], "remove": []}})) is None
    revision, data = run(store.read())
    assert revision == 1
    assert data["products"] == [{"id": "a"}]


def test_finishes_a_save_that_stopped_halfway(store: MongoStore, database: Database) -> None:
    run(store.save(0, {"sales": {"save": [{"id": "s0"}], "remove": []}}))
    many = [{"id": f"s{i}"} for i in range(1, 7)]
    database["sales"].fail_next_write = True
    with pytest.raises(RuntimeError):
        run(store.save(1, {"sales": {"save": many, "remove": ["s0"]}}))
    assert "pending" in database["state"].documents["data"]
    # Whoever comes next finishes it.
    revision, data = run(store.read())
    assert revision == 2
    assert [s["id"] for s in data["sales"]] == [f"s{i}" for i in range(1, 7)]
    assert "pending" not in database["state"].documents["data"]
    assert run(store.revision()) == 2


def test_tells_which_history_entries_exist(store: MongoStore) -> None:
    run(store.save(0, {"history": {"save": [{"id": "h1"}, {"id": "h2"}], "remove": []}}))
    assert run(store.existing_history(["h1", "h3"])) == {"h1"}
    assert run(store.existing_history([])) == set()


def _session(database: Database, *, active: bool = True, expires: object = None) -> None:
    database["users"].documents["u1"] = {"_id": "u1", "name": "Ana", "active": active}
    session = {"_id": "hash", "userId": "u1"}
    if expires is not None:
        session["expiresAt"] = expires
    database["sessions"].documents["hash"] = session


def test_finds_the_user_of_a_session(store: MongoStore, database: Database) -> None:
    now = datetime(2026, 12, 14, tzinfo=UTC)
    _session(database, expires=now + timedelta(minutes=1))
    assert run(store.session_user("hash", now))["name"] == "Ana"
    assert run(store.session_user("other", now)) is None


def test_an_ended_session_or_a_turned_off_user_is_nobody(
    store: MongoStore, database: Database
) -> None:
    now = datetime(2026, 12, 14, tzinfo=UTC)
    _session(database, expires=now)
    assert run(store.session_user("hash", now)) is None
    _session(database, active=False, expires=now + timedelta(days=1))
    assert run(store.session_user("hash", now)) is None


def test_a_session_without_an_end_is_not_ended_as_in_node(
    store: MongoStore, database: Database
) -> None:
    _session(database)
    assert run(store.session_user("hash", datetime.now(UTC))) is not None


def test_a_session_without_a_user_is_nobody(store: MongoStore, database: Database) -> None:
    database["sessions"].documents["hash"] = {"_id": "hash"}
    assert run(store.session_user("hash", datetime.now(UTC))) is None
