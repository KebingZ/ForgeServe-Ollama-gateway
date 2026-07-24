"""Transport-independent application errors."""

from __future__ import annotations


class ServiceError(Exception):
    def __init__(self, *, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


class AuthenticationError(ServiceError):
    pass


class AuthorizationError(ServiceError):
    pass


class NotFoundError(ServiceError):
    pass


class ConflictError(ServiceError):
    pass


class ValidationDomainError(ServiceError):
    pass


class DependencyUnavailableError(ServiceError):
    pass


class ModelTimeoutError(ServiceError):
    pass


class RateLimitExceededError(ServiceError):
    def __init__(
        self,
        *,
        code: str = "rate_limit_exceeded",
        detail: str = "The request rate limit has been exceeded.",
        retry_after_seconds: int,
        limit: int | None = None,
        remaining: int | None = 0,
    ) -> None:
        super().__init__(code=code, detail=detail)
        self.retry_after_seconds = retry_after_seconds
        self.limit = limit
        self.remaining = remaining


class CapacityExceededError(ServiceError):
    def __init__(
        self,
        *,
        code: str = "inference_capacity_exceeded",
        detail: str = "The inference queue is currently full.",
        retry_after_seconds: int = 5,
    ) -> None:
        super().__init__(code=code, detail=detail)
        self.retry_after_seconds = retry_after_seconds
