from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from tests.conftest import Database, add_session

TOKEN = "un-token-de-prueba"
COOKIE = {"Cookie": f"ilusia_session={TOKEN}"}
JSON = {"Content-Type": "application/json", **COOKIE}


def save(client: TestClient, revision: object, changes: object) -> object:
    return client.post(
        "/api/changes", json={"revision": revision, "changes": changes}, headers=JSON
    )


def test_every_data_route_needs_a_session(client: TestClient, database: Database) -> None:
    for method, path in (("GET", "/api/data"), ("GET", "/api/revision"), ("POST", "/api/changes")):
        response = client.request(method, path, headers={"Content-Type": "application/json"})
        assert response.status_code == 401, path
        assert response.json() == {"error": "Sign in first."}
    add_session(database, TOKEN, expires=datetime.now(UTC) - timedelta(seconds=1))
    assert client.get("/api/data", headers=COOKIE).status_code == 401
    add_session(database, TOKEN, active=False)
    assert client.get("/api/data", headers=COOKIE).status_code == 401


def test_saves_and_reads_the_data(client: TestClient, database: Database) -> None:
    add_session(database, TOKEN)
    response = save(client, 0, {"products": {"save": [{"id": "p1", "price": 12.5}], "remove": []}})
    assert response.status_code == 200
    assert response.json() == {"revision": 1}
    data = client.get("/api/data", headers=COOKIE)
    assert data.status_code == 200
    body = data.json()
    assert body["revision"] == 1
    assert body["data"]["products"] == [{"id": "p1", "price": 12.5}]
    assert set(body["data"]) >= {"sales", "history", "orders"}
    assert client.get("/api/revision", headers=COOKIE).json() == {"revision": 1}


def test_answers_409_when_the_data_changed(client: TestClient, database: Database) -> None:
    add_session(database, TOKEN)
    save(client, 0, {})
    response = save(client, 0, {"products": {"save": [{"id": "p1"}], "remove": []}})
    assert response.status_code == 409
    assert response.json() == {"error": "The data changed."}


def test_the_history_only_grows_and_says_who_saved(client: TestClient, database: Database) -> None:
    add_session(database, TOKEN, name="Ana López", username="ana")
    first = {"save": [{"id": "h1", "action": "venta", "user": "Otro"}], "remove": []}
    save(client, 0, {"history": first})
    again = {"save": [{"id": "h1", "action": "cambiada"}, {"id": "h2"}], "remove": ["h1"]}
    assert save(client, 1, {"history": again}).status_code == 200
    history = client.get("/api/data", headers=COOKIE).json()["data"]["history"]
    assert history == [
        {"id": "h1", "action": "venta", "user": "Ana López", "username": "ana"},
        {"id": "h2", "user": "Ana López", "username": "ana"},
    ]


def test_refuses_changes_that_are_not_valid(client: TestClient, database: Database) -> None:
    add_session(database, TOKEN)
    for revision, changes in (
        (-1, {}),
        ("0", {}),
        (0, {"nope": {"save": [], "remove": []}}),
        (0, {"products": {"save": [{"name": "sin id"}], "remove": []}}),
        (0, []),
    ):
        response = save(client, revision, changes)
        assert response.status_code == 400
        assert response.json() == {"error": "The changes are not valid."}


def test_reads_only_json_of_a_limited_size(client: TestClient, database: Database) -> None:
    add_session(database, TOKEN)
    wrong_type = client.post("/api/changes", content=b"{}", headers={**COOKIE})
    assert wrong_type.json() == {"error": "The content type is not valid."}
    not_json = client.post("/api/changes", content=b"{", headers=JSON)
    assert not_json.json() == {"error": "The content is not JSON."}
    empty = client.post("/api/changes", content=b"", headers=JSON)
    assert empty.json() == {"error": "The content is not JSON."}
    large = client.post("/api/changes", content=b" " * (15 * 1024 * 1024 + 1), headers=JSON)
    assert large.status_code == 400
    assert large.json() == {"error": "The content is too large."}


def test_answers_404_elsewhere_and_sends_safe_headers(client: TestClient) -> None:
    response = client.get("/api/nothing")
    assert response.status_code == 404
    assert response.json() == {"error": "Not found."}
    assert client.delete("/api/data").status_code == 404
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_serves_only_its_own_host_names(client: TestClient) -> None:
    assert client.get("/health", headers={"Host": "evil.example"}).status_code == 400


def test_health_tells_whether_the_database_answers(client: TestClient, database: Database) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    database.reachable = False
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"error": "The database could not be used."}
