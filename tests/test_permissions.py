from fastapi.testclient import TestClient

from app.services.permissions import (
    READERS,
    all_permissions,
    can,
    can_change_products,
    can_save,
    no_permissions,
    permissions_of,
    readable,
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


def test_each_user_receives_only_the_collections_of_their_sections() -> None:
    assert readable(all_permissions()) == list(READERS)
    assert readable(NOTHING) == []
    # Who changes the discounts needs the history, to never repeat a discount's code.
    assert "history" in readable({**NOTHING, "discounts": "edit"})
    only_cash = {**NOTHING, "cash": "view"}
    assert readable(only_cash) == ["sales", "expenses", "cashCuts", "purchases", "orders"]


def test_no_one_deletes_sales_or_orders() -> None:
    removal = {"save": [], "remove": ["x"]}
    assert not can_save(all_permissions(), {"sales": removal})
    assert not can_save(all_permissions(), {"orders": removal})
    assert can_save(all_permissions(), {"products": removal})
    assert not can_save(SELLER, {"products": removal})
    reorder = {"save": [], "remove": [], "orders": []}
    assert not can_save(SELLER, {"products": reorder})
    assert can_save(all_permissions(), {"products": reorder})


def test_who_sells_changes_only_the_stock() -> None:
    stored = {"id": "mug", "name": "Mug", "price": 100, "stock": 5}
    sold = {**stored, "stock": 4, "updatedAt": "b"}
    assert can_change_products(SELLER, [sold], [stored])
    assert can_change_products(SELLER, [{**sold, "price": 100.0, "stock": 4.0}], [stored])
    assert not can_change_products(SELLER, [{**sold, "price": 1}], [stored])
    assert not can_change_products(SELLER, [{**sold, "stock": True}], [stored])
    assert not can_change_products(SELLER, [{**sold, "stock": 4.5}], [stored])
    assert not can_change_products(SELLER, [sold], [])
    # As in JavaScript, `-0` is not `0`.
    assert not can_change_products(SELLER, [{**sold, "price": -0.0}], [{**stored, "price": 0}])
    assert can_change_products(SELLER, [{**sold, "price": 0.0}], [{**stored, "price": 0}])
    assert can_change_products(all_permissions(), [{"id": "new"}], [])


def test_the_api_sends_only_their_sections_and_checks_the_stock(
    client: TestClient, database: Database
) -> None:
    add_session(database, "admin-token", username="admin", permissions=all_permissions())
    admin = {**JSON, "Cookie": "ilusia_session=admin-token"}
    mug = {"id": "mug", "name": "Mug", "price": 100, "stock": 5}
    first = {
        "products": {"save": [mug], "remove": []},
        "expenses": {"save": [{"id": "e1"}], "remove": []},
    }
    assert (
        client.post(
            "/api/changes", json={"revision": 0, "changes": first}, headers=admin
        ).status_code
        == 200
    )
    add_session(database, TOKEN, permissions={**NOTHING, "sales": "edit"})
    data = client.get("/api/data", headers=JSON).json()["data"]
    assert data["products"] == [mug]
    assert "expenses" not in data

    def save(revision: int, changes: dict) -> int:
        body = {"revision": revision, "changes": changes}
        return client.post("/api/changes", json=body, headers=JSON).status_code

    products = lambda doc: {"products": {"save": [doc], "remove": []}}  # noqa: E731
    assert save(1, products({**mug, "price": 1})) == 403
    assert save(1, products({"id": "new", "stock": 1})) == 403
    assert save(1, products({**mug, "stock": 4})) == 200
    assert save(2, {"sales": {"save": [], "remove": ["s1"]}}) == 403
    # The products are checked at the revision the app had: an older or newer one is refused.
    assert save(1, products({**mug, "stock": 3})) == 409
    assert save(3, products({**mug, "stock": 3})) == 409
    assert save(2, products({**mug, "stock": 4})) == 200


def test_the_stock_is_checked_against_the_products_as_they_are_now(
    client: TestClient, database: Database
) -> None:
    add_session(database, "admin-token", username="admin", permissions=all_permissions())
    admin = {**JSON, "Cookie": "ilusia_session=admin-token"}
    mug = {"id": "mug", "name": "Mug", "price": 100, "stock": 5}

    def save(headers: dict, revision: int, doc: dict) -> int:
        body = {"revision": revision, "changes": {"products": {"save": [doc], "remove": []}}}
        return client.post("/api/changes", json=body, headers=headers).status_code

    assert save(admin, 0, mug) == 200
    assert save(admin, 1, {**mug, "price": 200}) == 200
    add_session(database, TOKEN, permissions={**NOTHING, "sales": "edit"})
    # A seller who still had the old price reads it again and retries; they can never put it back.
    assert save(JSON, 1, {**mug, "stock": 4}) == 409
    assert save(JSON, 2, {**mug, "stock": 4}) == 403
    assert client.get("/api/data", headers=admin).json()["data"]["products"][0]["price"] == 200
