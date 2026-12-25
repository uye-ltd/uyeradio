# syntax=docker/dockerfile:1
# Dependabot updates the pinned digest.
FROM alpine:3.25@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
LABEL org.opencontainers.image.description="Icecast for uyeradio" \
      org.opencontainers.image.licenses="MIT"
# The digest pins the Alpine release; its repository drops old package versions, so a pin would break builds.
# hadolint ignore=DL3018
RUN apk upgrade --no-cache \
    && apk add --no-cache icecast gettext-envsubst \
    && adduser -S -D -H -u 10001 radio
COPY icecast.xml.template /etc/icecast.xml.template
COPY --chmod=0755 entrypoint.sh /usr/local/bin/entrypoint.sh
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8000/status-json.xsl"]
ENTRYPOINT ["entrypoint.sh"]
