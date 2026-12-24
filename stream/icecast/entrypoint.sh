#!/bin/sh
# Writes the configuration with the passwords from the environment, then starts Icecast.
set -eu

: "${UYERADIO_ICECAST_SOURCE_PASSWORD:?is required}"
: "${UYERADIO_ICECAST_ADMIN_PASSWORD:?is required}"

xml_escape() {
  printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'
}

UYERADIO_ICECAST_SOURCE_PASSWORD=$(xml_escape "$UYERADIO_ICECAST_SOURCE_PASSWORD")
UYERADIO_ICECAST_ADMIN_PASSWORD=$(xml_escape "$UYERADIO_ICECAST_ADMIN_PASSWORD")
export UYERADIO_ICECAST_SOURCE_PASSWORD UYERADIO_ICECAST_ADMIN_PASSWORD

umask 077
# shellcheck disable=SC2016  # envsubst expects literal variable names.
envsubst '$UYERADIO_ICECAST_SOURCE_PASSWORD $UYERADIO_ICECAST_ADMIN_PASSWORD' \
  </etc/icecast.xml.template >/tmp/icecast.xml
unset UYERADIO_ICECAST_SOURCE_PASSWORD UYERADIO_ICECAST_ADMIN_PASSWORD

# Icecast writes a log file named "-" to stderr.
exec icecast -c /tmp/icecast.xml 2>&1
