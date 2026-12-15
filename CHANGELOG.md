# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions
follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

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

[Unreleased]: https://github.com/ilusCode/ilusia-data-api/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/ilusCode/ilusia-data-api/releases/tag/v1.0.0
