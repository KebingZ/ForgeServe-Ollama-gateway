"""Conversation and manually-created message endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from forgeserve.api.dependencies import (
    ApiContainer,
    get_api_container,
    get_current_principal,
)
from forgeserve.auth.principal import Principal
from forgeserve.schemas.common import CursorPage
from forgeserve.schemas.conversation import (
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
    MessageCreate,
    MessageRead,
)

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post(
    "",
    response_model=ConversationDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Create a conversation",
)
async def create_conversation(
    payload: ConversationCreate,
    container: Annotated[ApiContainer, Depends(get_api_container)],
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ConversationDetail:
    return await container.conversations.create(
        payload=payload,
        principal=principal,
    )


@router.get(
    "",
    response_model=CursorPage[ConversationSummary],
    summary="List the caller's conversations",
)
async def list_conversations(
    container: Annotated[ApiContainer, Depends(get_api_container)],
    principal: Annotated[Principal, Depends(get_current_principal)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: Annotated[str | None, Query()] = None,
) -> CursorPage[ConversationSummary]:
    items, next_cursor = await container.conversations.list(
        principal=principal,
        limit=limit,
        cursor=cursor,
    )
    return CursorPage(items=items, next_cursor=next_cursor)


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetail,
    summary="Get one conversation and its messages",
)
async def get_conversation(
    conversation_id: str,
    container: Annotated[ApiContainer, Depends(get_api_container)],
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ConversationDetail:
    return await container.conversations.get(
        conversation_id=conversation_id,
        principal=principal,
    )


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conversation",
)
async def delete_conversation(
    conversation_id: str,
    container: Annotated[ApiContainer, Depends(get_api_container)],
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> Response:
    await container.conversations.delete(
        conversation_id=conversation_id,
        principal=principal,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageRead,
    status_code=status.HTTP_201_CREATED,
    summary="Append a message without starting model inference",
)
async def add_message(
    conversation_id: str,
    payload: MessageCreate,
    container: Annotated[ApiContainer, Depends(get_api_container)],
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> MessageRead:
    return await container.conversations.add_message(
        conversation_id=conversation_id,
        payload=payload,
        principal=principal,
    )
