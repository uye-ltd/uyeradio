from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Final, final
from urllib.parse import urlsplit

import httpx2
import structlog

TIMEOUT: Final[float] = 2.0


def mount_listeners(document: object) -> Mapping[str, int]:
    """Read `status-json.xsl` into listeners by mount name; `source` may be absent or one object."""
    if not isinstance(document, Mapping) or not isinstance(document.get("icestats"), Mapping):
        raise ValueError("Not an Icecast status document")
    source = document["icestats"].get("source", [])
    mounts: dict[str, int] = {}
    for entry in source if isinstance(source, list) else [source]:
        if isinstance(entry, Mapping) and isinstance(entry.get("listenurl"), str):
            listeners = entry.get("listeners")
            name = urlsplit(entry["listenurl"]).path.lstrip("/")
            mounts[name] = listeners if isinstance(listeners, int) else 0
    return mounts


@final
class IcecastStatus:
    """Ask Icecast which mounts are live."""

    def __init__(self, client: httpx2.AsyncClient, url: str) -> None:
        self._client = client
        self._url = url

    async def mounts(self) -> Mapping[str, int] | None:
        """Listeners by live mount, or None when Icecast does not answer."""
        try:
            response = await self._client.get(self._url)
            response.raise_for_status()
            return mount_listeners(response.json())
        except (httpx2.HTTPError, ValueError) as exc:
            structlog.get_logger().warning("icecast_status_unavailable", reason=type(exc).__name__)
            return None


@asynccontextmanager
async def open_icecast(url: str) -> AsyncIterator[IcecastStatus]:
    """Open the HTTP client of the status page; Icecast is not contacted until asked."""
    # Icecast is on the container network, so proxy variables do not apply.
    async with httpx2.AsyncClient(timeout=TIMEOUT, trust_env=False) as client:
        yield IcecastStatus(client, url)
