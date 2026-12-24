from typing import ClassVar


class ServiceError(Exception):
    """Base class for expected use-case failures rendered by HTTP handlers."""

    # Stable machine-readable identifier in the problem body.
    code: ClassVar[str | None] = None


class NotFoundError(ServiceError):
    """The requested resource does not exist."""


class ConflictError(ServiceError):
    """The request conflicts with the current state of a resource."""


class InvalidInputError(ServiceError):
    """The request is well formed but its content cannot be used."""


class UnauthorizedError(ServiceError):
    """The request needs a login."""


class ForbiddenError(ServiceError):
    """The signed-in person may not do this."""


class TooLargeError(ServiceError):
    """An uploaded file is larger than allowed."""


class UnavailableError(ServiceError):
    """A service that the request depends on does not answer."""
