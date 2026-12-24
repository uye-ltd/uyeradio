from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from importlib.metadata import version
from typing import Annotated, Final, TypedDict

import structlog
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import Response
from fastapi.routing import APIRoute
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.dependencies.container import get_container
from app.api.dev_auth import router as dev_auth_router
from app.api.errors import register_error_handlers
from app.api.health import router as health_router
from app.api.internal import router as internal_router
from app.api.v1 import router as v1_router
from app.config import Settings, load_settings
from app.container import AppContainer, open_container, refresh_metrics
from app.core.logging import configure_logging
from app.core.middleware import BodyLimitMiddleware, RequestMiddleware
from app.core.telemetry import configure_tracing
from app.services.accounts import MAX_AVATAR_BYTES

DISTRIBUTION: Final[str] = "uyeradio"

# The largest request is the profile form with its picture.
MAX_BODY_BYTES: Final[int] = MAX_AVATAR_BYTES + 1024 * 1024


class State(TypedDict):
    """Lifespan state shared with requests."""

    container: AppContainer


def operation_id(route: APIRoute) -> str:
    """Generate stable OpenAPI operation IDs such as `health-live`."""
    return f"{route.tags[0]}-{route.name}" if route.tags else route.name


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an application with isolated settings and lifecycle."""
    config = settings if settings is not None else load_settings()
    docs = config.resolved_docs_enabled

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[State]:
        configure_logging(config.log_level, config.resolved_log_format)
        try:
            async with AsyncExitStack() as cleanup:
                if tracer_provider is not None:
                    cleanup.callback(tracer_provider.shutdown)
                container = await cleanup.enter_async_context(open_container(config))
                structlog.get_logger().info("application_started", environment=config.environment)
                yield {"container": container}
        finally:
            structlog.get_logger().info("application_stopped")

    application = FastAPI(
        title=config.name,
        version=version(DISTRIBUTION),
        lifespan=lifespan,
        generate_unique_id_function=operation_id,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )

    allowed_hosts = sorted(set(config.allowed_hosts) | {"localhost", "127.0.0.1"})
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=config.cors_allow_credentials,
        allow_methods=["*"],
        allow_headers=config.cors_allow_headers,
        expose_headers=["X-Request-ID"],
    )
    application.add_middleware(BodyLimitMiddleware, limit=MAX_BODY_BYTES)
    application.add_middleware(GZipMiddleware, minimum_size=1000)
    application.add_middleware(RequestMiddleware)

    register_error_handlers(application)
    application.include_router(health_router)
    application.include_router(v1_router)
    application.include_router(internal_router)
    if config.dev_user is not None:
        application.include_router(dev_auth_router)

    @application.get("/metrics", include_in_schema=False)
    async def metrics(container: Annotated[AppContainer, Depends(get_container)]) -> Response:
        """Serve Prometheus metrics on the internal application port."""
        await refresh_metrics(container)
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    tracer_provider = configure_tracing(application, config.otlp_endpoint, config.name)
    return application
