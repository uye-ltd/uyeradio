from typing import Annotated

from fastapi import Depends

from app.api.dependencies.container import get_container
from app.container import AppContainer
from app.infra.db import Database


def get_database(container: Annotated[AppContainer, Depends(get_container)]) -> Database:
    """Return the database opened by the application lifespan."""
    return container.database
