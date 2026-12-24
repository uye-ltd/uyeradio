# Build the virtual environment, then copy it into a slim runtime. Build context: server/.
FROM ghcr.io/astral-sh/uv:0.12.24@sha256:3af4716e991d6956a41e573eab705d0ee08500cd829ed30293eb8472f372c65a AS uv

FROM python:3.14-slim@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project --no-editable
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

# Hot reload for compose.dev.yaml, which mounts src read-only; an editable install reads it.
FROM build AS development
RUN uv sync --locked --no-dev \
    && useradd --system --uid 10001 --user-group --no-create-home uyeradio \
    && install --directory --owner=uyeradio --group=uyeradio /data /playlists
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UYERADIO_CHANNELS_FILE=/etc/uyeradio/channels.json \
    UYERADIO_DATA_DIR=/data
USER uyeradio
EXPOSE 8020
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8020", "--reload", "--reload-dir", "/app/src", "--no-access-log"]

FROM python:3.14-slim@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e
# Apply Debian security fixes that the pinned base image does not include yet.
# pip is unused at runtime; its bundled SBOM lists vendored libraries that scanners flag.
RUN apt-get update \
    && apt-get upgrade --yes --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall --yes --root-user-action=ignore pip \
    && useradd --system --uid 10001 --user-group --no-create-home uyeradio \
    && install --directory --owner=uyeradio --group=uyeradio /data /playlists
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UYERADIO_CHANNELS_FILE=/etc/uyeradio/channels.json \
    UYERADIO_DATA_DIR=/data
USER uyeradio
WORKDIR /app
EXPOSE 8020
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8020/live', timeout=2)"]
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8020", "--no-access-log", "--proxy-headers", "--forwarded-allow-ips=*", "--timeout-graceful-shutdown", "20"]
