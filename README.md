# Ilusia data API

Reads the store data of the Ilusia sales manager and saves the app's changes, with FastAPI and
MongoDB: products, categories, sales, customers, discounts, history, images, expenses, cash cuts,
purchases and orders.

The Ilusia service (Node) forwards `GET /api/data` and `POST /api/changes` here when its
`DATA_API_URL` is set, and asks `GET /api/revision` for the revision it sends to each tab that
opens the live notices; the screens keep calling the same routes. This API reads and writes the
collections exactly as the Node service does (`server/database.mjs` in Ilusia), byte for byte, so
both, and the backups API, can work on the same data. The Node service still checks each request's
session, sends the live notices and serves the app.

```mermaid
flowchart LR
  B["Browser"] --> N["Ilusia service (Node)<br/>127.0.0.1:4300"]
  N -- "/api/data, /api/changes,<br/>/api/revision" --> A["Data API (this)<br/>127.0.0.1:4340, in Kiri"]
  N -- "checks each session" --> M[("MongoDB<br/>state, products, sales, ...")]
  A --> M
  A -. "MONGODB_URI" .-> I["Infisical"]
```

## Routes

| Route               | Who           | Answer                                                                                         |
| ------------------- | ------------- | ---------------------------------------------------------------------------------------------- |
| `GET /api/data`     | signed in     | `{revision, data}`: the user's collections, in the order their documents were added.           |
| `POST /api/changes` | signed in     | `{revision, changes}` → `{revision}`, the new one; `409` if the data changed since `revision`. |
| `GET /api/revision` | signed in     | `{revision}`, the current one.                                                                 |
| `GET /health`       | this computer | `{status: "ok"}` when MongoDB can be used; the container's health check.                       |

`changes` holds, for each collection that changes, `{save: [documents], remove: [keys], orders?:
[positions]}`. Documents are keyed by `id`, and categories by `name`. Errors answer
`{"error": "..."}`, like the Node service: `400` for a request that is not valid, `401` signed out,
`403` with the code `not-allowed` when the user's permissions do not allow a save, `409` the data
changed, and `503` that MongoDB cannot be used.

## Rules

- **Revision:** the `state` document holds it, and it goes up by one with every save. A save only
  applies to the revision the app had; otherwise it answers `409` and the app reads the data again.
- **All or nothing:** a save is first recorded as `pending` together with the new revision, then
  applied, then `pending` is removed. If it stops halfway, the next request finishes it; applying
  the same changes twice leaves the same result. Reading and saving run one at a time.
- **Order:** each document keeps the position in which it was added (`order`), even when updated
  later, unless the save gives one in `orders`.
- **History:** it only grows. Entries already recorded are left as they are, none is removed, and
  each new one is stamped with the name and user name of the session that saved it
  (`user`, `username`), whatever the screen sent.
- **Sessions:** the `ilusia_session` cookie's token is looked up by its SHA-256 in `sessions`, kept
  by the sign-in API, and its user must be active. The Node service checks it too.
- **Permissions:** what an employee may do in each section, kept in their user by the sign-in API
  (1.1.0 or later). A save needs `edit` in a section that changes each collection it touches, with
  the same list as the Node service: `products` for `inventory`, `sales` and `orders` (a sale
  takes the stock, a delivered order makes its sale), `expenses` and `cashCuts` for `cash`, and so
  on; `history` for any of them. Administrators, and users without permissions saved, may save
  everything; saved permissions that are not valid allow nothing. The Node service checks it
  first; this API checks it again for a save that reaches it some other way. Besides:
  - No save deletes a sale or an order, not even an administrator's: they are canceled.
  - Without `edit` in `inventory`, a save may only change the `stock` (and `updatedAt`) of
    products that exist, as a sale does, and may not reorder them: each product it keeps is
    compared with the stored one, read at the revision the app had (`409` first if it is not the
    current one, so the app reads the data again and retries).
  - `GET /api/data` sends only the collections the user receives, and leaves the others out:
    `READERS` lists the sections that show or need each one, and `view` in any of them is enough.
    It needs Ilusia 1.8.0 or later, which shows the collections left out as empty; install both
    together.
- **Requests** are read as the Node service reads them: only `application/json`, at most 15 MB,
  with `JSON.parse`'s rules (key order, `-0`, numbers too large, lone surrogates), and saved as
  Node's MongoDB library saves them: whole numbers within 32 bits as `int32`, others as `double`.
  `tests/node_vectors.json` holds what the Node service sends to MongoDB for a set of saves, and the
  tests check that this API sends the same bytes. The one exception is a revision sent as `-0`:
  Node looks it up as the `double` -0 and this API as the whole number 0, which MongoDB takes as
  the same revision.
- Only requests addressed to `localhost` or `127.0.0.1` are served (`ALLOWED_HOSTS`), the API docs
  are off (`ENABLE_DOCS`) and the request lines are not logged.

## Settings

Environment variables, or Docker secrets in `/run/secrets` for the keys.

| Variable                  | Default                     | Purpose                                         |
| ------------------------- | --------------------------- | ----------------------------------------------- |
| `MONGODB_URI`             | (from Infisical)            | The database, if given directly.                |
| `INFISICAL_DOMAIN`        |                             | The Infisical server where `MONGODB_URI` lives. |
| `INFISICAL_PROJECT_ID`    |                             | Ilusia's project, as in its `.infisical.yaml`.  |
| `INFISICAL_ENV`           | `dev`                       | The environment.                                |
| `INFISICAL_CLIENT_ID`     |                             | Machine identity (secret).                      |
| `INFISICAL_CLIENT_SECRET` |                             | Machine identity (secret).                      |
| `ALLOWED_HOSTS`           | `["localhost","127.0.0.1"]` | Names it answers to.                            |
| `STARTUP_RETRY_SECONDS`   | `60`                        | Wait before stopping when Infisical fails.      |
| `ENABLE_DOCS`             | `false`                     | Interactive docs at `/docs`.                    |
| `UVICORN_HOST`            | `0.0.0.0` in the image      | Where it listens; `127.0.0.1` on the server.    |
| `UVICORN_PORT`            | `4340` in the image         | The port.                                       |

## Running it in Kiri, on the Mac

1. Copy `.env.example` to `.env` and set `INFISICAL_PROJECT_ID`.
2. Run `./scripts/up.sh`. It reads the Infisical keys from the Keychain entries the Ilusia app
   uses (`ilusia-infisical`) and passes them as compose secrets.
3. `docker ps` shows `ilusia-data-api` as `(healthy)`, listening on `127.0.0.1:4340`.
4. In Ilusia, add `DATA_API_URL=http://127.0.0.1:4340` to `local.env` and restart `npm start`.

## Running it on the server

Next to the Ilusia container, in `~/ilusia/data-api`:

```sh
git clone -b main https://github.com/ilusCode/ilusia-data-api.git ~/ilusia/data-api
cd ~/ilusia/data-api
printf 'INFISICAL_PROJECT_ID=...\nINFISICAL_ENV=dev\n' > .env
./scripts/up-server.sh
```

`scripts/up-server.sh` takes the keys from `~/ilusia/infisical.env`, the file of the Ilusia
container. `compose.server.yaml` uses the server's network and listens only on `127.0.0.1:4340`.
Then set `DATA_API_URL: http://127.0.0.1:4340` in Ilusia's `compose.yaml`.

## Development

```sh
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
MONGODB_URI=... .venv/bin/uvicorn app.main:app --port 4340 --reload
```

`requirements.txt` names the packages the API uses; `requirements.lock`, which the container
installs, pins them and every package they need, with their hashes. After changing
`requirements.txt`, run `scripts/lock.sh` and commit both. CI audits the lock with `pip-audit` on
every change and every Monday.

The tests use a MongoDB in memory and a fake Infisical, so they need neither MongoDB nor keys.
Never point `MONGODB_URI` at the store's database while developing: a save changes its real data.

## Layout

```
app/
  main.py                 app factory, startup, error answers
  api/data.py             /api/data, /api/changes, /api/revision
  api/health.py           /health
  api/http.py             JSON bodies and cookies, as the Node service reads them
  api/dependencies.py     who is signed in
  core/config.py          settings (environment and Docker secrets)
  core/infisical.py       reads MONGODB_URI from Infisical
  core/js.py              JSON as JavaScript reads and writes it, numbers as Node saves them
  services/data.py        rules: valid changes, the history, sessions
  services/permissions.py what each employee may see and change, as the Node service checks it
  repositories/data.py    MongoDB: revision, pending saves, order
tests/
  node_vectors.json       what the Node service sends to MongoDB, to compare with
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [CHANGELOG](CHANGELOG.md). Report security problems
privately, as [SECURITY.md](SECURITY.md) explains. Everyone follows the
[Code of Conduct](CODE_OF_CONDUCT.md).

## License

[GPL-3.0](LICENSE), the same as Ilusia.
