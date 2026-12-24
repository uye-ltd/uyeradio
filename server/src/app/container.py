from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import final

from app.config import Settings
from app.infra.db import Database


@final
@dataclass(frozen=True)
class AppContainer:
    """Hold the resources owned by one application."""

    settings: Settings
    database: Database


@asynccontextmanager
async def open_container(settings: Settings) -> AsyncIterator[AppContainer]:
    """Open the application's resources; close them in reverse order."""
    async with AsyncExitStack() as stack:
        database = Database(settings.database)
        stack.push_async_callback(database.close)
        await database.open()

        yield AppContainer(settings=settings, database=database)
