#!/bin/sh
# Builds and starts the data API in Kiri. The Infisical keys come from the macOS Keychain, the
# same entries the Ilusia app uses, and are only passed to this command, never written to a file.
set -eu
cd "$(dirname "$0")/.."

SERVICE=ilusia-infisical
key() {
  security find-generic-password -s "$SERVICE" -a "$1" -w 2>/dev/null || {
    echo "Falta la entrada «$1» de $SERVICE en el Llavero." >&2
    exit 1
  }
}

INFISICAL_CLIENT_ID="$(key client-id)"
INFISICAL_CLIENT_SECRET="$(key client-secret)"
INFISICAL_DOMAIN="$(key domain)"
export INFISICAL_CLIENT_ID INFISICAL_CLIENT_SECRET INFISICAL_DOMAIN

KIRI="${KIRI:-$HOME/.kiri/bin/kiri}"
# The other three APIs share the «apis» project: they are not orphans of this one.
export COMPOSE_IGNORE_ORPHANS=true
"$KIRI" compose build

# Until now each API was its own Compose project, named like its repository. Its container has
# the same fixed name, so it is removed once the new image is built, just before starting it,
# with that project's network.
old="$("$KIRI" ps -aq --filter label=com.docker.compose.project=ilusia-data-api)"
[ -z "$old" ] || "$KIRI" rm -f $old
"$KIRI" network rm ilusia-data-api_default >/dev/null 2>&1 || true

exec "$KIRI" compose up -d "$@"
