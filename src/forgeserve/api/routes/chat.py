"""Chat completion and cancellation endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import StreamingResponse

from forgeserve.api.dependencies import (
    ApiContainer,
    ChatPrincipalDep,
    RequestIdDep,
    get_api_container,
    get_current_principal,
)
from forgeserve.api.sse import SSE_HEADERS, stream_sse
from forgeserve.auth.principal import Principal
from forgeserve.schemas.chat import (
    CancellationResponse,
    ChatCompletionRequest,
    ChatCompletionResponse,
)

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post(
    "/completions",
    response_model=ChatCompletionResponse,
    status_code=status.HTTP_200_OK,
    summary="Create a model completion",
    description=(
        "Returns JSON when stream=false, or a text/event-stream response when "
        "stream=true. Streaming events are token, usage, completed, and error."
    ),
    responses={
        200: {
            "description": "Completion response or SSE token stream",
            "content": {
                "application/json": {
                    "schema": {"$ref": "#/components/schemas/ChatCompletionResponse"}
                },
                "text/event-stream": {"schema": {"type": "string"}},
            },
        },
        401: {"description": "Missing or invalid API key"},
        429: {"description": "Rate limit exceeded"},
        503: {"description": "Inference queue or model unavailable"},
        504: {"description": "Model response timed out"},
    },
)
async def create_chat_completion(
    payload: ChatCompletionRequest,
    request: Request,
    response: Response,
    container: Annotated[ApiContainer, Depends(get_api_container)],
    principal: ChatPrincipalDep,
    request_id: RequestIdDep,
) -> ChatCompletionResponse | StreamingResponse:
    """Run a completion while keeping HTTP concerns out of the service layer."""

    if payload.stream:
        event_source = container.chat.stream(
            payload=payload,
            principal=principal,
            request_id=request_id,
        )
        return StreamingResponse(
            stream_sse(request=request, source=event_source),
            media_type="text/event-stream",
            headers={**SSE_HEADERS, "X-Request-ID": request_id},
        )

    result = await container.chat.complete(
        payload=payload,
        principal=principal,
        request_id=request_id,
    )
    response.headers["X-Request-ID"] = request_id
    return result


@router.delete(
    "/completions/{request_id}",
    response_model=CancellationResponse,
    summary="Cancel an active completion",
)
async def cancel_chat_completion(
    request_id: str,
    container: Annotated[ApiContainer, Depends(get_api_container)],
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> CancellationResponse:
    cancelled = await container.chat.cancel(
        request_id=request_id,
        principal=principal,
    )
    return CancellationResponse(request_id=request_id, cancelled=cancelled)
