#!/usr/bin/env bash
# The full login: registration, a taken name, an account without a name, saving a track and logout,
# against a real Keycloak with the realm files of infra-keycloak and a real uye-gate.
# Usage: login-test.sh <checkout of infra-keycloak> <checkout of uye-gate>
# Needs Docker, openssl and Python 3.14+. Own Compose projects, random secrets and throwaway
# volumes. Turnstile is faked as in the tests of infra-keycloak. Image names come from
# UYERADIO_IMAGE_PREFIX, UYERADIO_IMAGE_TAG, KEYCLOAK_IMAGE, KEYCLOAK_CONFIG_IMAGE, UYE_GATE_IMAGE.
# `tmp` and `open_registration` come from lib.sh of infra-keycloak, which shellcheck cannot follow.
# shellcheck disable=SC2154
set -euo pipefail

RADIO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
keycloak_root="$(cd "${1:?usage: login-test.sh <infra-keycloak> <uye-gate>}" && pwd)"
UYE_GATE_DIR="$(cd "${2:?usage: login-test.sh <infra-keycloak> <uye-gate>}" && pwd)"
export UYE_GATE_DIR
export TEST_KEYCLOAK_PORT="${TEST_KEYCLOAK_PORT:-18216}" TEST_MAILPIT_PORT="${TEST_MAILPIT_PORT:-18225}"
export KEYCLOAK_IMAGE="${KEYCLOAK_IMAGE:-uyeradio-keycloak:local}"
export KEYCLOAK_CONFIG_IMAGE="${KEYCLOAK_CONFIG_IMAGE:-uyeradio-keycloak-config:local}"

# Provides the secrets, $tmp, the fakes of Cloudflare, build, compose, job and with_realm.
# shellcheck source=/dev/null
. "$keycloak_root/tests/lib.sh"
project="uyeradio-login-kc-$$"

export UYERADIO_AUTH_NETWORK="${project}_default"
export UYERADIO_CLIENT_PORT=0 UYERADIO_POSTGRES_PORT=0 UYERADIO_EDGE_PORT=0
export UYERADIO_ENVIRONMENT=production
unset UYERADIO_DEV_USER UYERADIO_MUSIC UYERADIO_PLAYLIST_RULES UYERADIO_ALLOWED_HOSTS
GATE_ENCRYPTION_KEY="$(secret)"
export GATE_ENCRYPTION_KEY
radio() {
  docker compose --env-file /dev/null -p "uyeradio-login-$$" \
    -f "$RADIO_ROOT/compose.yaml" -f "$RADIO_ROOT/compose.auth.yaml" "$@"
}

# Replaces the trap of lib.sh, which knows only the Keycloak project.
finish() {
  local status=$?
  if [ "$status" -ne 0 ]; then
    radio logs --no-color --tail 30 gate server || true
    [ ! -s "$tmp/job.log" ] || tail -n 40 "$tmp/job.log"
  fi
  radio down -v --remove-orphans >/dev/null 2>&1 || true
  compose --profile job down -v --remove-orphans >/dev/null 2>&1 || true
  rm -r "$tmp"
  exit "$status"
}
trap finish EXIT

step 'Keycloak with open registration and Turnstile'
build
compose up -d --wait >/dev/null 2>&1
job bootstrap > "$tmp/job.log" 2>&1
turnstile_on
with_realm "$open_registration" apply

step 'uyeradio and uye-gate'
radio up -d --wait --wait-timeout 180 > "$tmp/job.log" 2>&1
edge="$(radio port edge 80)"

step 'logins'
PYTHONPATH="$keycloak_root/tests" EDGE_PORT="${edge##*:}" python3 "$RADIO_ROOT/scripts/login/check.py"

echo
echo 'login checks passed'
