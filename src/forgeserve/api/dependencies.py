"""FastAPI dependencies and the API-to-application service contracts.

Cross-layer dependencies
------------------------
The concrete implementations referenced by the protocols in this file will be
created outside the API package. ``forgeserve.main`` will construct them during
application startup and store one :class:`ApiContainer` on
``app.state.api_container``.

This API module deliberately depends on interfaces, not PostgreSQL sessions,
Redis clients, or the model server. Later modules only need to implement these
protocols; no route code should need to change.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Annotated, Any, Protocol, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from forgeserve.auth.principal import Principal
from forgeserve.errors import AuthenticationError, AuthorizationError
from forgeserve.schemas.chat import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    StreamEvent,
)
from forgeserve.schemas.conversation import (
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
    MessageCreate,
    MessageRead,
)
from forgeserve.schemas.feedback import FeedbackCreate, FeedbackRead
from forgeserve.schemas.health import ReadinessResponse
from forgeserve.schemas.model import ModelActivationResponse, ModelRead


class AuthenticationService(Protocol):
    """CROSS-LAYER: implemented by ``auth/service.py``."""

    async def authenticate_api_key(self, raw_api_key: str) -> Principal: ...


class RateLimiter(Protocol):
    """CROSS-LAYER: implemented by ``rate_limit/redis_limiter.py``."""

    async def check(self, *, principal: Principal, operation: str) -> None:
        """Consume one request allowance or raise RateLimitExceededError."""
        ...


class ChatService(Protocol):
    """CROSS-LAYER: implemented by ``inference/chat_service.py``."""

    async def complete(
        self,
        *,
        payload: ChatCompletionRequest,
        principal: Principal,
        request_id: str,
    ) -> ChatCompletionResponse: ...

    def stream(
        self,
        *,
        payload: ChatCompletionRequest,
        principal: Principal,
        request_id: str,
    ) -> AsyncIterator[StreamEvent]: ...

    async def cancel(self, *, request_id: str, principal: Principal) -> bool: ...


class ConversationService(Protocol):
    """CROSS-LAYER: implemented by ``conversations/service.py``."""

    async def create(
        self, *, payload: ConversationCreate, principal: Principal
    ) -> ConversationDetail: ...

    async def list(
        self, *, principal: Principal, limit: int, cursor: str | None
    ) -> tuple[list[ConversationSummary], str | None]: ...

    async def get(self, *, conversation_id: str, principal: Principal) -> ConversationDetail: ...

    async def delete(self, *, conversation_id: str, principal: Principal) -> None: ...

    async def add_message(
        self,
        *,
        conversation_id: str,
        payload: MessageCreate,
        principal: Principal,
    ) -> MessageRead: ...


class FeedbackService(Protocol):
    """CROSS-LAYER: implemented by ``feedback/service.py``."""

    async def submit(
        self,
        *,
        request_id: str,
        payload: FeedbackCreate,
        principal: Principal,
    ) -> FeedbackRead: ...


class HealthService(Protocol):
    """CROSS-LAYER: implemented by ``observability/health.py``."""

    async def readiness(self) -> ReadinessResponse: ...


class ModelService(Protocol):
    """CROSS-LAYER: implemented by ``inference/model_registry.py``."""

    async def list_models(self, *, principal: Principal) -> list[ModelRead]: ...

    async def activate(self, *, model_id: str, principal: Principal) -> ModelActivationResponse: ...


@dataclass(frozen=True, slots=True)
class ApiContainer:
    """Application-owned service container consumed by FastAPI dependencies."""

    authentication: AuthenticationService
    rate_limiter: RateLimiter
    chat: ChatService
    conversations: ConversationService
    feedback: FeedbackService
    health: HealthService
    models: ModelService


bearer_scheme = HTTPBearer(auto_error=False)


def get_api_container(request: Request) -> ApiContainer:
    """Return the startup-created container or fail loudly on misconfiguration."""

    container = getattr(request.app.state, "api_container", None)
    if container is None:
        raise RuntimeError(
            "ApiContainer is not configured. Set app.state.api_container "
            "during the application lifespan."
        )
    return cast(ApiContainer, container)


def get_request_id(request: Request) -> str:
    """Read the ID installed by RequestContextMiddleware."""

    request_id = getattr(request.state, "request_id", None)
    if request_id is None:
        raise RuntimeError("request.state.request_id is missing. Install RequestContextMiddleware.")
    return str(request_id)


async def get_current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    container: Annotated[ApiContainer, Depends(get_api_container)],
) -> Principal:
    """Authenticate a Bearer API key without leaking it into logs or errors."""

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError(
            code="missing_api_key",
            detail="Provide an API key using the Authorization: Bearer header.",
        )
    return await container.authentication.authenticate_api_key(credentials.credentials)


async def enforce_chat_rate_limit(
    principal: Annotated[Principal, Depends(get_current_principal)],
    container: Annotated[ApiContainer, Depends(get_api_container)],
) -> Principal:
    """Apply the inexpensive request-rate check before inference begins."""

    await container.rate_limiter.check(
        principal=principal,
        operation="chat_completion",
    )
    return principal


def require_scope(scope: str) -> Callable[..., Any]:
    """Build a FastAPI dependency that enforces one API-key scope."""

    async def dependency(
        principal: Annotated[Principal, Depends(get_current_principal)],
    ) -> Principal:
        if scope not in principal.scopes:
            raise AuthorizationError(
                code="insufficient_scope",
                detail=f"This operation requires the '{scope}' scope.",
            )
        return principal

    return dependency


ContainerDep = Annotated[ApiContainer, Depends(get_api_container)]
RequestIdDep = Annotated[str, Depends(get_request_id)]
PrincipalDep = Annotated[Principal, Depends(get_current_principal)]
ChatPrincipalDep = Annotated[Principal, Depends(enforce_chat_rate_limit)]
