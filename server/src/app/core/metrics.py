import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS: Final[Counter] = Counter(
    "app_http_requests_total",
    "HTTP requests by method, route and status",
    ["method", "route", "status"],
)
HTTP_DURATION: Final[Histogram] = Histogram(
    "app_http_request_duration_seconds",
    "HTTP request duration by method and route",
    ["method", "route"],
)
HTTP_IN_PROGRESS: Final[Gauge] = Gauge(
    "app_http_requests_in_progress",
    "HTTP requests currently being handled",
)
STORAGE_AVAILABLE: Final[Gauge] = Gauge(
    "app_storage_available",
    "Whether a configured storage backend passed its latest readiness probe",
    ["backend"],
)
DATABASE_OPERATIONS: Final[Counter] = Counter(
    "app_database_operations_total",
    "Database operations by backend, operation and result",
    ["backend", "operation", "result"],
)
DATABASE_DURATION: Final[Histogram] = Histogram(
    "app_database_operation_duration_seconds",
    "Database operation duration by backend and operation",
    ["backend", "operation"],
)
ICECAST_UP: Final[Gauge] = Gauge(
    "app_icecast_up",
    "Whether the latest Icecast status request succeeded",
)
CHANNEL_UP: Final[Gauge] = Gauge(
    "app_channel_up",
    "Whether the channel's mount is live on Icecast",
    ["channel"],
)
CHANNEL_LISTENERS: Final[Gauge] = Gauge(
    "app_channel_listeners",
    "Listeners of the channel's mount",
    ["channel"],
)
CHANNEL_TRACK_AGE: Final[Gauge] = Gauge(
    "app_channel_track_age_seconds",
    "Seconds since the current track of the channel started",
    ["channel"],
)
PLAYLIST_BUILT: Final[Gauge] = Gauge(
    "app_channel_playlist_built",
    "Whether the latest build of the channel's playlist succeeded",
    ["channel"],
)
SSE_CONNECTIONS: Final[Gauge] = Gauge("app_sse_connections", "Open event streams")


@asynccontextmanager
async def observe_database_operation(backend: str, operation: str) -> AsyncIterator[None]:
    """Record an operation's duration and success or failure."""
    started = time.perf_counter()
    result = "ok"
    try:
        yield
    except Exception:
        result = "error"
        raise
    finally:
        DATABASE_OPERATIONS.labels(backend=backend, operation=operation, result=result).inc()
        DATABASE_DURATION.labels(backend=backend, operation=operation).observe(
            time.perf_counter() - started
        )
