from typing import Annotated

from fastapi import Depends

from app.api.dependencies.container import get_container
from app.container import AppContainer
from app.infra.covers import FileCoverStore
from app.services.radio import Radio


def get_radio(container: Annotated[AppContainer, Depends(get_container)]) -> Radio:
    """Return the radio of the current application."""
    return container.radio


def get_covers(container: Annotated[AppContainer, Depends(get_container)]) -> FileCoverStore:
    """Return the cover files of the current application."""
    return container.covers
