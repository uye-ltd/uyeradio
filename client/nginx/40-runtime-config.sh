#!/bin/sh
# Renders the nginx conf, the security headers, and /config.js from the APP_<KEY> variables listed in config-keys.json (set-but-empty counts as set).
# Same output as renderRuntimeConfig in scripts/runtime-config.ts.
set -eu

# The two directories are overridden only by the tests of this script.
etc=${RUNTIME_CONFIG_ETC:-/etc/uyeradio}
out=${RUNTIME_CONFIG_OUT:-/tmp/nginx}
keys_file=$etc/config-keys.json
target=$out/config.js

# The API origin goes into the CSP, so only an origin with a port in 1-65535 is accepted; same rule
# as src/shared/config/schema.ts.
if ! awk 'BEGIN {
  value = ENVIRON["APP_API_BASE_URL"]
  if (value == "") exit 0
  if (value !~ "^https?://([A-Za-z0-9.-]+|\\[[0-9A-Fa-f:.]+\\])(:[0-9]+)?/?$") exit 1
  port = value
  sub(/\/$/, "", port)
  if (port !~ /:[0-9]+$/) exit 0
  sub(/.*:/, "", port)
  exit !(port + 0 >= 1 && port + 0 <= 65535)
}'; then
  echo "APP_API_BASE_URL must be empty or an http(s) origin with a port in 1-65535 and no path, query, or fragment" >&2
  exit 1
fi

# The browser may call the configured API origin in addition to the page origin.
api_base_url=${APP_API_BASE_URL:-}
# The quotes are part of the CSP value.
# shellcheck disable=SC2089
CSP_CONNECT_SRC="'self'${api_base_url:+ ${api_base_url%/}}"
# shellcheck disable=SC2090
export CSP_CONNECT_SRC

# Everything generated lives under /tmp (tmpfs), so the image runs with a read-only root filesystem.
mkdir -p "$out/conf"
# Only these variables are substituted; nginx's own $variables stay untouched.
# shellcheck disable=SC2016
envsubst '${API_UPSTREAM} ${ICECAST_UPSTREAM} ${NGINX_RESOLVER}' < "$etc/default.conf.template" > "$out/conf/default.conf"
# shellcheck disable=SC2016
envsubst '${CSP_CONNECT_SRC}' < "$etc/security-headers.conf.template" > "$out/security-headers.conf"

# Only the keys of the config schema, sorted as `pnpm config:keys` wrote them; other APP_* variables
# never reach the browser. Values come from ENVIRON, so newlines survive, and are escaped as
# JSON.stringify does, with `<` encoded so a value cannot close the surrounding script element.
json=$(grep -o '"[A-Z0-9_]*"' "$keys_file" | tr -d '"' | awk '
  BEGIN {
    for (i = 1; i < 32; i++) escape[sprintf("%c", i)] = sprintf("\\u%04x", i)
    escape["\b"] = "\\b"; escape["\t"] = "\\t"; escape["\n"] = "\\n"
    escape["\f"] = "\\f"; escape["\r"] = "\\r"
    escape["\\"] = "\\\\"; escape["\""] = "\\\""; escape["<"] = "\\u003c"
  }
  ("APP_" $0) in ENVIRON {
    value = ENVIRON["APP_" $0]
    encoded = ""
    for (i = 1; i <= length(value); i++) {
      char = substr(value, i, 1)
      encoded = encoded (char in escape ? escape[char] : char)
    }
    printf "%s\"%s\":\"%s\"", separator, $0, encoded
    separator = ","
  }
')
printf 'window.__APP_CONFIG__ = {%s};\n' "$json" > "$target"
