from types import TracebackType
from typing import Protocol, Self


class UnitOfWork(Protocol):
    """One transaction; exiting without `commit` rolls back."""

    async def __aenter__(self) -> Self: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None:
        """Commit the work done so far."""
        ...

    async def rollback(self) -> None:
        """Discard the work done so far."""
        ...
