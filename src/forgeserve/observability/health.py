from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable

from redis.asyncio import Redis
from sqlalchemy import text

from forgeserve.database.session import AsyncSessionFactory
from forgeserve.inference.model_registry import ModelRegistry
from forgeserve.schemas.health import ComponentHealth, ReadinessResponse


class HealthService:
    def __init__(
        self,
        *,
        session_factory: AsyncSessionFactory,
        redis: Redis,
        registry: ModelRegistry,
    ) -> None:
        self._sessions = session_factory
        self._redis = redis
        self._registry = registry

    async def readiness(self) -> ReadinessResponse:
        database, redis, model = await asyncio.gather(
            self._check("postgres", self._database_check),
            self._check("redis", self._redis_check),
            self._check("model", self._model_check),
        )
        components = {database[0]: database[1], redis[0]: redis[1], model[0]: model[1]}
        ready = all(item.status == "healthy" for item in components.values())
        return ReadinessResponse(
            status="ready" if ready else "not_ready",
            components=components,
        )

    async def _check(
        self, name: str, operation: Callable[[], Awaitable[None]]
    ) -> tuple[str, ComponentHealth]:
        started = time.monotonic()
        try:
            await asyncio.wait_for(operation(), timeout=3.0)
            return name, ComponentHealth(
                status="healthy",
                latency_ms=round((time.monotonic() - started) * 1000, 2),
            )
        except Exception as exc:
            return name, ComponentHealth(
                status="unhealthy",
                latency_ms=round((time.monotonic() - started) * 1000, 2),
                detail=type(exc).__name__,
            )

    async def _database_check(self) -> None:
        async with self._sessions() as session:
            await session.execute(text("SELECT 1"))

    async def _redis_check(self) -> None:
        if not await self._redis.ping():
            raise RuntimeError("Redis ping returned false")

    async def _model_check(self) -> None:
        runtime = self._registry.resolve(None)
        if not await runtime.client.health():
            raise RuntimeError("Active model health check failed")
