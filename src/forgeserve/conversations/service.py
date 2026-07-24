from __future__ import annotations

import json

from forgeserve.auth.principal import Principal
from forgeserve.conversations.repository import ConversationRepository, encode_cursor
from forgeserve.database.models import Conversation, Message
from forgeserve.errors import NotFoundError, ValidationDomainError
from forgeserve.schemas.conversation import (
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
    MessageCreate,
    MessageRead,
)


class ConversationService:
    def __init__(self, repository: ConversationRepository) -> None:
        self._repository = repository

    async def create(
        self, *, payload: ConversationCreate, principal: Principal
    ) -> ConversationDetail:
        conversation = await self._repository.create(
            user_id=principal.user_id,
            title=payload.title,
        )
        return ConversationDetail(
            id=conversation.id,
            title=conversation.title,
            message_count=0,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            messages=[],
        )

    async def list(
        self, *, principal: Principal, limit: int, cursor: str | None
    ) -> tuple[list[ConversationSummary], str | None]:
        try:
            rows = await self._repository.list_for_user(
                user_id=principal.user_id,
                limit=limit,
                cursor=cursor,
            )
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValidationDomainError(
                code="invalid_cursor",
                detail="The conversation cursor is invalid or expired.",
            ) from exc

        has_more = len(rows) > limit
        page = rows[:limit]
        items = [self._summary(conversation, count) for conversation, count in page]
        next_cursor = None
        if has_more and page:
            last = page[-1][0]
            next_cursor = encode_cursor(last.updated_at, last.id)
        return items, next_cursor

    async def get(self, *, conversation_id: str, principal: Principal) -> ConversationDetail:
        conversation = await self._require(conversation_id, principal.user_id)
        return self._detail(conversation)

    async def delete(self, *, conversation_id: str, principal: Principal) -> None:
        deleted = await self._repository.soft_delete(
            conversation_id=conversation_id,
            user_id=principal.user_id,
        )
        if not deleted:
            raise self._not_found()

    async def add_message(
        self,
        *,
        conversation_id: str,
        payload: MessageCreate,
        principal: Principal,
    ) -> MessageRead:
        message = await self._repository.add_message(
            conversation_id=conversation_id,
            user_id=principal.user_id,
            role=payload.role,
            content=payload.content,
        )
        if message is None:
            raise self._not_found()
        return self._message(message)

    async def _require(self, conversation_id: str, user_id: str) -> Conversation:
        conversation = await self._repository.get_for_user(
            conversation_id=conversation_id,
            user_id=user_id,
        )
        if conversation is None:
            raise self._not_found()
        return conversation

    @staticmethod
    def _summary(conversation: Conversation, count: int = 0) -> ConversationSummary:
        return ConversationSummary(
            id=conversation.id,
            title=conversation.title,
            message_count=count,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
        )

    @classmethod
    def _detail(cls, conversation: Conversation) -> ConversationDetail:
        messages = [cls._message(message) for message in conversation.messages]
        return ConversationDetail(
            id=conversation.id,
            title=conversation.title,
            message_count=len(messages),
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            messages=messages,
        )

    @staticmethod
    def _message(message: Message) -> MessageRead:
        return MessageRead(
            id=message.id,
            conversation_id=message.conversation_id,
            role=message.role,
            content=message.content,
            created_at=message.created_at,
        )

    @staticmethod
    def _not_found() -> NotFoundError:
        return NotFoundError(
            code="conversation_not_found",
            detail="The conversation was not found.",
        )
