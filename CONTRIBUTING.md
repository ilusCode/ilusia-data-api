# Contributing

Thank you for helping with the data API of Ilusia. This guide explains how the work is
organized.

## Branches

- `main` is the only long-lived branch, and what the server runs.
- Work on a short branch of your own and open the pull request to `main`.

## Getting started

See [Development](README.md#development). The tests use a store in memory and a fake Infisical, so
they need neither MongoDB nor keys. Never use the store's database for tests: a save there changes
the store's real data.

## Before opening a pull request

```sh
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/python -m pytest
```

The CI workflow runs the same checks, and builds the container image, on every push and pull
request.

## Conventions

- Code, comments, docs and the CHANGELOG are in English.
- The API must stay compatible with Ilusia's Node service (`server/database.mjs` and
  `stampHistory` in `server/users.mjs`): the same routes and answers, the same `state` revision,
  and the same writes to MongoDB, byte for byte. `tests/node_vectors.json` holds what the Node
  service sends for a set of saves; when the Node rules change, make the vectors again from it and
  change both places.
- Errors answer `{"error": "..."}`.
- Small commits, each with one change and a message that says what it does.
- Each change adds a line to the `Unreleased` section of [CHANGELOG.md](CHANGELOG.md) and
  updates the [README](README.md) if it changes routes, rules or settings.
- Pin the versions in `requirements.txt` and `requirements-dev.txt`. After changing
  `requirements.txt`, run `scripts/lock.sh` and commit `requirements.lock` with it: the container
  installs only the lock, and CI fails if it lacks a version named in `requirements.txt`.
- Dependabot updates `requirements.txt` but not `requirements.lock`, so its pip pull requests fail
  CI until someone checks out their branch, runs `scripts/lock.sh` and pushes the lock to it. After
  that push Dependabot no longer rebases the branch, and `@dependabot recreate` would drop it.

## Labels

Each pull request gets one label, which puts it in a category of the release notes
([.github/release.yml](.github/release.yml)): `breaking-change`, `security`, `enhancement`, `bug`,
`documentation`, `dependencies` (Dependabot adds it), `maintenance` or `release`. Use
`skip-changelog` to leave a pull request out of the notes.

## What never goes in the repository

This repository is public. Do not commit `.env`, Infisical keys, connection strings, passwords,
session cookies, server names or addresses, or the store's data: products, sales, customers or
backups.

## Reporting problems

Use the issue templates for bugs and ideas. Report security problems privately, as
[SECURITY.md](SECURITY.md) explains.

By contributing, you agree that your work is published under the [GPL-3.0 license](LICENSE),
and you follow the [Code of Conduct](CODE_OF_CONDUCT.md).
