#!/bin/sh
# Builds and starts the data API on the server. The Infisical keys come from the server's key
# file, the one the Ilusia container uses (~/ilusia/infisical.env by default), and only reach the
# container as secrets.
set -eu
cd "$(dirname "$0")/.."

KEYS="${INFISICAL_KEYS:-$HOME/ilusia/infisical.env}"
if [ ! -r "$KEYS" ]; then
  echo "Falta el archivo con la llave de Infisical: $KEYS" >&2
  exit 1
fi
set -a
. "$KEYS"
set +a

exec "${KIRI:-kiri}" compose -f compose.yaml -f compose.server.yaml up -d --build "$@"
