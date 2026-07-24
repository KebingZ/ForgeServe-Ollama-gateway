"""Orchestrator-facing liveness and readiness probes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from forgeserve.api.dependencies import ApiContainer, get_api_container
from forgeserve.schemas.health import LivenessResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get(
    "/health/live",
    response_model=LivenessResponse,
    include_in_schema=False,
)
async def liveness() -> LivenessResponse:
    """Prove only that the API event loop can serve a request."""

    return LivenessResponse(status="alive")


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
    include_in_schema=False,
)
async def readiness(
    response: Response,
    container: Annotated[ApiContainer, Depends(get_api_container)],
) -> ReadinessResponse:
    """Report dependency state without throwing away component-level details."""

    snapshot = await container.health.readiness()
    if snapshot.status != "ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return snapshot
