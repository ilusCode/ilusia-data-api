from fastapi.testclient import TestClient

from app.services.permissions import (
    all_permissions,
    can,
    can_save,
    no_permissions,
    permissions_of,
)
from tests.conftest import Database, add_session

TOKEN = "un-token-de-prueba"
JSON = {"Content-Type": "application/json", "Cookie": f"ilusia_session={TOKEN}"}

# An employee who may only sell, and see the inventory.
SELLER = {
    **all_permissions(),
    "orders": "none",
    "inventory": "view",
    "customers": "none",
    "discounts": "none",
    "cash": "none",
}
NOTHING = dict.fromkeys(all_permissions(), "none")


def test_administrators_and_users_from_before_may_do_everything() -> None:
    every = all_permissions()
    assert permissions_of({"role": "admin", "permissions": NOTHING}) == every
    assert permissions_of({"role": "employee"}) == every
    assert permissions_of({"role": "employee", "permissions": None}) == every
    assert permissions_of({"role": "employee", "permissions": SELLER}) == SELLER


def test_permissions_that_are_not_valid_give_nothing() -> None:
    assert no_permissions() == NOTHING
    for saved in ["nada", [], {"sales": "banana"}, {"sales": None}, {"unknown": "view"}]:
        assert permissions_of({"role": "employee", "permissions": saved}) == NOTHING
    assert not can_save(permissions_of({"role": "employee", "permissions": "nada"}), {"sales": {}})


def test_a_level_includes_the_ones_below_it() -> None:
    assert can(SELLER, "sales", "view")
    assert can(SELLER, "inventory", "view")
    assert not can(SELLER, "inventory", "edit")
    assert not can(SELLER, "reports", "edit")
    assert not can(SELLER, "nothing", "view")
    assert not can({}, "sales", "view")


def test_a_save_may_change_only_what_the_sections_of_the_user_change() -> None:
    assert can_save(SELLER, {"sales": {}, "products": {}, "history": {}})
    assert not can_save(SELLER, {"categories": {}})
    assert not can_save(SELLER, {"expenses": {}})
    assert not can_save({**NOTHING, "sales": "view"}, {"history": {}})
    assert can_save({**NOTHING, "cash": "edit"}, {"cashCuts": {}, "history": {}})
    # What is not valid is left for the save's own checks, as in the Node service.
    assert can_save(NOTHING, {"unknown": {}})
    assert can_save(NOTHING, None)
    assert can_save(NOTHING, [])


def test_refuses_a_save_the_permissions_do_not_allow(
    client: TestClient, database: Database
) -> None:
    add_session(database, TOKEN, permissions=SELLER)
    for changes in ({"expenses": {"save": []}}, {"categories": {"save": []}}):
        response = client.post(
            "/api/changes", json={"revision": 0, "changes": changes}, headers=JSON
        )
        assert response.status_code == 403, changes
        assert response.json() == {
            "error": "You are not allowed to do this.",
            "code": "not-allowed",
        }
    assert client.get("/api/revision", headers=JSON).json() == {"revision": 0}
    allowed = client.post(
        "/api/changes",
        json={"revision": 0, "changes": {"sales": {"save": [], "remove": []}}},
        headers=JSON,
    )
    assert allowed.status_code == 200
