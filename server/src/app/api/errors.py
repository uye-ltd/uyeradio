from collections.abc import Mapping
from http import HTTPStatus
from typing import Any, Final

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.responses import Response

from app.core.problems import PROBLEM_MEDIA_TYPE, Problem, problem_response
from app.services.errors import (
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    ServiceError,
    TooLargeError,
    UnauthorizedError,
    UnavailableError,
)


def problem_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """Document error statuses as problem details in OpenAPI."""
    content = {PROBLEM_MEDIA_TYPE: {"schema": {"$ref": "#/components/schemas/Problem"}}}
    return {
        status: {"model": Problem, "description": HTTPStatus(status).phrase, "content": content}
        for status in statuses
    }


PROBLEM_RESPONSES: Final[dict[int | str, dict[str, Any]]] = problem_responses(422, 500, 503)


async def http_error(request: Request, exc: Exception) -> Response:
    """Render an HTTP exception as a problem response."""
    if not isinstance(exc, HTTPException):
        raise TypeError("Expected HTTPException")
    return problem_response(
        exc.status_code,
        detail=exc.detail,
        instance=request.url.path,
        headers=exc.headers,
    )


async def validation_error(request: Request, exc: Exception) -> Response:
    """Render request validation failures as problem responses."""
    if not isinstance(exc, RequestValidationError):
        raise TypeError("Expected RequestValidationError")

    # The input stays out: it may be a secret, or text that no JSON response can carry.
    errors = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
    return problem_response(
        422,
        detail="Request validation failed",
        instance=request.url.path,
        errors=errors,
    )


ERROR_STATUS: Final[Mapping[type[ServiceError], int]] = {
    UnauthorizedError: 401,
    ForbiddenError: 403,
    NotFoundError: 404,
    ConflictError: 409,
    TooLargeError: 413,
    InvalidInputError: 422,
    UnavailableError: 503,
}


def status_for_error(exc: ServiceError) -> int:
    """Resolve the HTTP status of a service error from the nearest mapped base class."""
    for cls in type(exc).__mro__:
        if cls in ERROR_STATUS:
            return ERROR_STATUS[cls]
    return 500


async def service_error(request: Request, exc: Exception) -> Response:
    """Render a service error as a problem response."""
    if not isinstance(exc, ServiceError):
        raise TypeError("Expected ServiceError")
    status = status_for_error(exc)
    return problem_response(
        status,
        detail=str(exc),
        code=exc.code,
        instance=request.url.path,
        headers={"WWW-Authenticate": "Bearer"} if status == HTTPStatus.UNAUTHORIZED else None,
    )


def register_error_handlers(application: FastAPI) -> None:
    """Render HTTP, validation and use-case errors as RFC 9457 problem details."""
    application.add_exception_handler(HTTPException, http_error)
    application.add_exception_handler(RequestValidationError, validation_error)
    for error_type in ERROR_STATUS:
        application.add_exception_handler(error_type, service_error)
