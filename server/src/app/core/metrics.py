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
    "Seconds since the latest track of the channel started",
    ["channel"],
)
PLAYLIST_BUILT: Final[Gauge] = Gauge(
    "app_channel_playlist_built",
    "Whether the latest build of the channel's playlist succeeded",
    ["channel"],
)
SCHEDULE_END: Final[Gauge] = Gauge(
    "app_channel_schedule_end_timestamp_seconds",
    "Unix time at which the channel's known schedule ends; 0 without one",
    ["channel"],
)
BROKER_CONNECTED: Final[Gauge] = Gauge(
    "app_broker_connected",
    "Whether the broker connection is up; 0 also when no broker is configured",
)
BROADCAST_MESSAGES: Final[Counter] = Counter(
    "app_broadcast_messages_total",
    "Messages from uyecast by kind and result: applied, stale, rejected or retried",
    ["kind", "result"],
)
AIR_LOG_PENDING: Final[Gauge] = Gauge(
    "app_air_log_pending",
    "Plays that the broker has not confirmed yet; they also pile up without a broker",
)
SSE_CONNECTIONS: Final[Gauge] = Gauge("app_sse_connections", "Open event streams")
