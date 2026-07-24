"""Translate domain/application failures into stable HTTP problem responses.

Cross-layer dependency
----------------------
``src/forgeserve/errors.py`` will define the service exceptions imported here.
Services should raise those exceptions without importing FastAPI. This module is
the only place that decides their HTTP status codes and response headers.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

from forgeserve.errors import (
    AuthenticationError,
    AuthorizationError,
    CapacityExceededError,
    ConflictError,
    DependencyUnavailableError,
    ModelTimeoutError,
    NotFoundError,
    RateLimitExceededError,
    ServiceError,
    ValidationDomainError,
)

logger = logging.getLogger(__name__)


class ProblemDetails(BaseModel):
    """RFC 9457-inspired error document returned by every API failure."""

    model_config = ConfigDict(extra="forbid")

    type: str = "about:blank"
    title: str
    status: int
    detail: str
    code: str
    request_id: str | None = None
    errors: list[dict[str, Any]] | None = None


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return str(value) if value is not None else None


def _problem_response(
    request: Request,
    *,
    status: int,
    title: str,
    detail: str,
    code: str,
    errors: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ProblemDetails(
        type=f"https://forgeserve.dev/problems/{code}",
        title=title,
        status=status,
        detail=detail,
        code=code,
        request_id=_request_id(request),
        errors=errors,
    )
    return JSONResponse(
        status_code=status,
        content=body.model_dump(exclude_none=True),
        headers=headers,
        media_type="application/problem+json",
    )


async def service_error_handler(request: Request, exc: ServiceError) -> JSONResponse:
    """Map typed service failures without exposing internal exception details."""

    status, title = 500, "Internal server error"
    headers: dict[str, str] = {}

    if isinstance(exc, AuthenticationError):
        status, title = 401, "Authentication failed"
        headers["WWW-Authenticate"] = "Bearer"
    elif isinstance(exc, AuthorizationError):
        status, title = 403, "Permission denied"
    elif isinstance(exc, NotFoundError):
        status, title = 404, "Resource not found"
    elif isinstance(exc, ConflictError):
        status, title = 409, "Conflict"
    elif isinstance(exc, ValidationDomainError):
        status, title = 422, "Request cannot be processed"
    elif isinstance(exc, RateLimitExceededError):
        status, title = 429, "Rate limit exceeded"
        headers["Retry-After"] = str(max(1, exc.retry_after_seconds))
        if exc.limit is not None:
            headers["X-RateLimit-Limit"] = str(exc.limit)
        if exc.remaining is not None:
            headers["X-RateLimit-Remaining"] = str(exc.remaining)
    elif isinstance(exc, CapacityExceededError):
        status, title = 503, "Inference capacity unavailable"
        headers["Retry-After"] = str(max(1, exc.retry_after_seconds))
    elif isinstance(exc, ModelTimeoutError):
        status, title = 504, "Model response timed out"
    elif isinstance(exc, DependencyUnavailableError):
        status, title = 503, "Service temporarily unavailable"

    if status >= 500:
        logger.error(
            "service_error",
            extra={
                "request_id": _request_id(request),
                "error_code": exc.code,
                "error_type": type(exc).__name__,
            },
        )

    return _problem_response(
        request,
        status=status,
        title=title,
        detail=exc.detail,
        code=exc.code,
        headers=headers,
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [
        {
            "location": ".".join(str(part) for part in error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return _problem_response(
        request,
        status=422,
        title="Invalid request",
        detail="One or more request fields are invalid.",
        code="request_validation_failed",
        errors=errors,
    )


async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _problem_response(
        request,
        status=exc.status_code,
        title="HTTP error",
        detail=str(exc.detail),
        code="http_error",
        headers=dict(exc.headers or {}),
    )


async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled_exception",
        extra={"request_id": _request_id(request)},
    )
    return _problem_response(
        request,
        status=500,
        title="Internal server error",
        detail="An unexpected error occurred.",
        code="internal_error",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Install handlers in most-specific to least-specific order."""

    app.add_exception_handler(ServiceError, service_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unexpected_error_handler)
