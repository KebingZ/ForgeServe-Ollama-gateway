from __future__ import annotations

from typing import Literal

from forgeserve.schemas.common import APIModel


class LivenessResponse(APIModel):
    status: Literal["alive"]


class ComponentHealth(APIModel):
    status: Literal["healthy", "unhealthy"]
    latency_ms: float | None = None
    detail: str | None = None


class ReadinessResponse(APIModel):
    status: Literal["ready", "not_ready"]
    components: dict[str, ComponentHealth]
