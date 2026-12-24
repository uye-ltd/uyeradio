from dataclasses import dataclass
from typing import ClassVar, Protocol, final

from app.services.errors import UnauthorizedError, UnavailableError


@final
@dataclass(frozen=True, slots=True)
class Identity:
    """Who a verified login belongs to."""

    subject: str

    # None when the login does not name the person yet.
    username: str | None = None


@final
class LoginRequiredError(UnauthorizedError):
    """The request carries no valid login."""

    def __init__(self) -> None:
        super().__init__("Log in to continue")


@final
class IdentityUnavailableError(UnavailableError):
    """The keys that verify access tokens cannot be fetched."""

    code: ClassVar[str | None] = "identity_unavailable"

    def __init__(self) -> None:
        super().__init__("The login service is unavailable; try again later")


class IdentityVerifier(Protocol):
    """Verify access tokens issued by the identity provider."""

    async def verify(self, token: str) -> Identity | None:
        """Return the identity of a valid token, or None for any other token."""
        ...
