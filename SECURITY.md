# Security policy

## Supported versions

Only the latest version gets fixes.

## Reporting a problem

Do not open a public issue. Report it privately with
[Report a vulnerability](https://github.com/ilusCode/ilusia-data-api/security/advisories/new),
with the steps to reproduce it and the version or commit.

You will get an answer within 7 days. Once it is fixed, it is published in the CHANGELOG and,
if you want, with credit to you.

## How the data API is meant to run

- Only the Ilusia service, on the same computer, should reach it. It listens on `127.0.0.1` only,
  never on the network or the open internet.
- It only answers to the host names in `ALLOWED_HOSTS`, the API docs are off by default, and it
  does not log the request lines.
- Every data route needs a session, checked here too, not only by the Ilusia service: the session
  cookie's token is looked up by its SHA-256 in the `sessions` the sign-in API keeps, and its user
  must be active.
- The history only grows: a save cannot change or remove an entry already recorded, and each new
  one is stamped with the name and user name of the session that saved it, whatever was sent.
- A save is all or nothing, and only applies to the revision the app had; a save that stops
  halfway is finished by the next request. Requests are read as JSON only, up to 15 MB.
- `MONGODB_URI` is read from Infisical when the API starts. The Infisical keys reach the container
  as Docker secrets, never in the image or in the repository.
- The container runs as a user without privileges, with all capabilities dropped.

See [Rules](README.md#rules) and [Settings](README.md#settings) for the details.
