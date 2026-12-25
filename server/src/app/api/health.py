from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response

from app.api.dependencies.container import get_container
from app.api.dependencies.database import get_database
from app.api.errors import problem_responses
from app.container import AppContainer
from app.infra.db import Database

router = APIRouter(tags=["health"], responses=problem_responses(500))


@router.get("/live")
async def live() -> dict[str, str]:
    """Report that the HTTP process is alive."""
    return {"status": "ok"}


@router.get("/ready")
async def ready(
    database: Annotated[Database, Depends(get_database)],
    container: Annotated[AppContainer, Depends(get_container)],
    response: Response,
) -> dict[str, object]:
    """Report readiness; 503 only when the database does not answer."""
    status: Literal["ok", "unavailable"] = "ok" if await database.check() else "unavailable"
    if status != "ok":
        response.status_code = 503
    broker = "disabled"
    if container.broker is not None:
        broker = "ok" if container.broker.connected else "unavailable"
    return {"status": status, "dependencies": {"database": status, "broker": broker}}
