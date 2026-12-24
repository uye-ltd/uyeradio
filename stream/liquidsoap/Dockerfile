# syntax=docker/dockerfile:1
# Dependabot updates the pinned digest.
FROM savonet/liquidsoap:v2.4.7@sha256:df13c9fd44a38b0dc5f7bf6f9123906384bd7618041647ca3fa999d8e1b94797
LABEL org.opencontainers.image.description="Liquidsoap for uyeradio" \
      org.opencontainers.image.licenses="MIT"
USER root
# The same uid as in the server image, which writes the playlists.
# Debian security fixes that the pinned base image does not include yet.
# /playlists gives a new volume to that uid, whichever container mounts it first.
RUN apt-get update \
    && apt-get upgrade --yes --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --no-create-home radio \
    && install --directory --owner=radio /playlists
COPY *.liq /app/
USER 10001
ENV LIQ_CACHE_USER_DIR=/tmp/liquidsoap-cache
HEALTHCHECK --interval=30s --timeout=3s --start-period=30s \
  CMD ["sh", "-c", "find /tmp/healthy -mmin -1 | grep -q ."]
CMD ["/app/radio.liq"]
