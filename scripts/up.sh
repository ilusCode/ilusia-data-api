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

exec "${KIRI:-$HOME/.kiri/bin/kiri}" compose up -d --build "$@"
