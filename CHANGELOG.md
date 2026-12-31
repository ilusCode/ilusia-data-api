# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions
follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.2.4] - 2026-12-31

### Changed

- **The four APIs form one group in Kiri.** They share the Compose project `apis`; this one is its
  `data` service, with its own network on the Mac. The container keeps the name `ilusia-data-api`.
  The start scripts build the image, remove the container of the old project once, and start it
  ignoring the other APIs as orphans. Never use `--remove-orphans`: it would remove the others.

## [1.2.3] - 2026-12-24

### Changed

- **Dependencies:** FastAPI 0.168.4 and Uvicorn 0.58.0; for development, httpx2 2.18.2 and Ruff
  0.17.8. `requirements.lock` is written again with `scripts/lock.sh`.
- **CI actions updated.** `actions/checkout` v5 → v7 and `actions/setup-python` v6 → v7.

## [1.2.2] - 2026-12-22

### Fixed

- **Dependabot proposes updates again.** Its proposals went to `develop`, a branch this repository
  no longer has, so none arrived; they now go to `main`, and CI runs on pushes to `main` only.
  CONTRIBUTING says `main` is the only long-lived branch, as it is, and explains that
  Dependabot's pip pull requests need `scripts/lock.sh` on their branch before CI passes, since
  Dependabot does not update the lock.

## [1.2.1] - 2026-12-21

### Security

- **Every package is locked and audited.** `requirements.lock` lists every package the API needs,
  the packages they need included, at an exact version and with the hashes of their files; the
  container installs only those, and refuses a file whose hash does not match. CI looks for known
  vulnerabilities in them on every change and every Monday (`pip-audit`). After changing
  `requirements.txt`, `scripts/lock.sh` writes the lock again.

### Added

- **Requests and responses in the README.** An example of what each route receives and answers,
  errors included, so the API can be understood and checked by hand without reading the code.

## [1.2.0] - 2026-12-21

### Security

- **Permissions that are not valid allow nothing.** An employee whose saved permissions could not
  be read, such as an unknown section or level, could save everything, as an administrator. Now
  they may save nothing. Users without permissions saved, from before they existed, still may save
  everything, as before.
- **Each employee receives only the data of their sections.** `GET /api/data` sent every
  collection to anyone signed in. Now it leaves out the ones the user does not receive: it sends
  each one only to who may see a section that uses it, as the Ilusia service decides (`READERS`).
  It needs Ilusia 1.8.0 or later, which shows the collections left out as empty; with an earlier
  one, the screens of an employee with limited permissions fail. Install both together.
- **Who sells changes only the stock of the products.** Without `edit` in the inventory, a save
  may only change how many of each existing product are in stock, checked at the revision the app
  had (`409` if it is older); a hand-made request could change their prices, costs or names, add
  them, delete them or reorder them.
- **No one deletes a sale or an order.** The app cancels them instead; a save that deletes one is
  refused with `403`.

## [1.1.0] - 2026-12-15

### Added

- **Saves are checked against what each employee may do.** `POST /api/changes` answers `403` with
  the code `not-allowed`, like the Ilusia service (1.6.0), when the permissions the sign-in API
  (1.1.0) keeps in the user do not allow changing what the save changes. The Ilusia service already
  checks them before passing a save on; now a save that reaches this API some other way is refused
  too. Administrators and users without permissions saved may save everything, as before.

## [1.0.0] - 2026-12-14

### Added

- **The store data of Ilusia, as a separate service.** `GET /api/data`, `POST /api/changes` and
  `GET /api/revision`, with the same answers, revision, pending saves and order as the Ilusia
  service (1.5.0), so both, and the backups API, can work on the same data. The Ilusia service
  forwards those routes here when `DATA_API_URL` is set.
- **The same writes as the Node service, byte for byte.** Requests are read with `JSON.parse`'s
  rules and saved with the number types Node's MongoDB library uses; tests compare them with what
  the Node service sends for the same saves. Only a revision sent as `-0` is looked up as `0`, the
  same revision for MongoDB.
- **The history only grows,** with each new entry stamped with who saved it, and every route checks
  the session itself, in the collections the sign-in API keeps.
- **Health check** at `/health`, a container that runs as a user without privileges, scripts to
  start it in Kiri on the Mac and on the server, and a CI workflow with the checks, the tests and
  the image build.

[Unreleased]: https://github.com/ilusCode/ilusia-data-api/compare/v1.2.4...HEAD
[1.2.4]: https://github.com/ilusCode/ilusia-data-api/compare/v1.2.3...v1.2.4
[1.2.3]: https://github.com/ilusCode/ilusia-data-api/compare/v1.2.2...v1.2.3
[1.2.2]: https://github.com/ilusCode/ilusia-data-api/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/ilusCode/ilusia-data-api/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/ilusCode/ilusia-data-api/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/ilusCode/ilusia-data-api/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/ilusCode/ilusia-data-api/releases/tag/v1.0.0
