"""User evaluation-signal endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from forgeserve.api.dependencies import (
    ApiContainer,
    get_api_container,
    get_current_principal,
)
from forgeserve.auth.principal import Principal
from forgeserve.schemas.feedback import FeedbackCreate, FeedbackRead

router = APIRouter(prefix="/responses", tags=["feedback"])


@router.post(
    "/{request_id}/feedback",
    response_model=FeedbackRead,
    status_code=status.HTTP_201_CREATED,
    summary="Record an evaluation signal for a model response",
)
async def submit_feedback(
    request_id: str,
    payload: FeedbackCreate,
    container: Annotated[ApiContainer, Depends(get_api_container)],
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> FeedbackRead:
    return await container.feedback.submit(
        request_id=request_id,
        payload=payload,
        principal=principal,
    )
