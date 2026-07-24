"""Model registry endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from forgeserve.api.dependencies import (
    ApiContainer,
    get_api_container,
    get_current_principal,
    require_scope,
)
from forgeserve.auth.principal import Principal
from forgeserve.schemas.model import ModelActivationResponse, ModelRead

router = APIRouter(prefix="/models", tags=["models"])


@router.get(
    "",
    response_model=list[ModelRead],
    summary="List available model versions",
)
async def list_models(
    container: Annotated[ApiContainer, Depends(get_api_container)],
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> list[ModelRead]:
    return await container.models.list_models(principal=principal)


@router.post(
    "/{model_id}/activate",
    response_model=ModelActivationResponse,
    summary="Activate a loaded model version",
)
async def activate_model(
    model_id: str,
    container: Annotated[ApiContainer, Depends(get_api_container)],
    principal: Annotated[Principal, Depends(require_scope("models:write"))],
) -> ModelActivationResponse:
    return await container.models.activate(
        model_id=model_id,
        principal=principal,
    )
