from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime

from forgeserve.auth.permissions import MODELS_WRITE
from forgeserve.auth.principal import Principal
from forgeserve.errors import AuthorizationError, DependencyUnavailableError, NotFoundError
from forgeserve.inference.client import InferenceClient
from forgeserve.schemas.model import ModelActivationResponse, ModelRead


@dataclass(frozen=True, slots=True)
class ModelRuntime:
    id: str
    backend: str
    client: InferenceClient


class ModelRegistry:
    def __init__(self, runtimes: list[ModelRuntime], *, active_model_id: str) -> None:
        self._runtimes = {runtime.id: runtime for runtime in runtimes}
        if active_model_id not in self._runtimes:
            raise ValueError("active_model_id does not exist in runtimes")
        self._active_model_id = active_model_id
        self._lock = asyncio.Lock()

    @property
    def active_model_id(self) -> str:
        return self._active_model_id

    def resolve(self, requested_model: str | None) -> ModelRuntime:
        model_id = requested_model or self._active_model_id
        runtime = self._runtimes.get(model_id)
        if runtime is None:
            raise NotFoundError(
                code="model_not_found",
                detail=f"Model '{model_id}' is not configured.",
            )
        return runtime

    async def list_models(self, *, principal: Principal) -> list[ModelRead]:
        async def inspect(runtime: ModelRuntime) -> ModelRead:
            healthy = await runtime.client.health()
            status = "active" if runtime.id == self._active_model_id else "standby"
            if not healthy:
                status = "unavailable"
            return ModelRead(
                id=runtime.id,
                backend=runtime.backend,
                status=status,
                healthy=healthy,
            )

        return list(await asyncio.gather(*(inspect(item) for item in self._runtimes.values())))

    async def activate(self, *, model_id: str, principal: Principal) -> ModelActivationResponse:
        if MODELS_WRITE not in principal.scopes:
            raise AuthorizationError(
                code="insufficient_scope",
                detail=f"This operation requires the '{MODELS_WRITE}' scope.",
            )
        runtime = self.resolve(model_id)
        if not await runtime.client.health():
            raise DependencyUnavailableError(
                code="model_unhealthy",
                detail=f"Model '{model_id}' failed its health check.",
            )
        async with self._lock:
            previous = self._active_model_id
            self._active_model_id = model_id
        return ModelActivationResponse(
            model_id=model_id,
            previous_model_id=previous,
            status="active",
            activated_at=datetime.now(UTC),
        )

    async def close(self) -> None:
        seen: set[int] = set()
        for runtime in self._runtimes.values():
            if id(runtime.client) not in seen:
                seen.add(id(runtime.client))
                await runtime.client.close()
