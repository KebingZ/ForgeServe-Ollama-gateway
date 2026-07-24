from __future__ import annotations

import base64
import json
from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import selectinload

from forgeserve.database.models import Conversation, Message, new_id, utcnow
from forgeserve.database.session import AsyncSessionFactory


def encode_cursor(updated_at: datetime, conversation_id: str) -> str:
    payload = json.dumps({"updated_at": updated_at.isoformat(), "id": conversation_id})
    return base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    padded = cursor + "=" * (-len(cursor) % 4)
    value = json.loads(base64.urlsafe_b64decode(padded).decode())
    return datetime.fromisoformat(value["updated_at"]), str(value["id"])


class ConversationRepository:
    def __init__(self, session_factory: AsyncSessionFactory) -> None:
        self._sessions = session_factory

    async def create(self, *, user_id: str, title: str | None) -> Conversation:
        async with self._sessions() as session:
            conversation = Conversation(id=new_id("conv"), user_id=user_id, title=title)
            session.add(conversation)
            await session.commit()
            await session.refresh(conversation)
            return conversation

    async def list_for_user(
        self, *, user_id: str, limit: int, cursor: str | None
    ) -> list[tuple[Conversation, int]]:
        query = (
            select(Conversation, func.count(Message.id).label("message_count"))
            .outerjoin(Message, Message.conversation_id == Conversation.id)
            .where(Conversation.user_id == user_id, Conversation.deleted_at.is_(None))
            .group_by(Conversation.id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .limit(limit + 1)
        )
        if cursor:
            updated_at, conversation_id = decode_cursor(cursor)
            query = query.where(
                or_(
                    Conversation.updated_at < updated_at,
                    and_(
                        Conversation.updated_at == updated_at,
                        Conversation.id < conversation_id,
                    ),
                )
            )
        async with self._sessions() as session:
            result = await session.execute(query)
            return [(row[0], int(row[1])) for row in result.all()]

    async def get_for_user(self, *, conversation_id: str, user_id: str) -> Conversation | None:
        async with self._sessions() as session:
            result = await session.execute(
                select(Conversation)
                .options(selectinload(Conversation.messages))
                .where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user_id,
                    Conversation.deleted_at.is_(None),
                )
            )
            return result.scalar_one_or_none()

    async def soft_delete(self, *, conversation_id: str, user_id: str) -> bool:
        async with self._sessions() as session:
            conversation = await session.scalar(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user_id,
                    Conversation.deleted_at.is_(None),
                )
            )
            if conversation is None:
                return False
            conversation.deleted_at = utcnow()
            conversation.updated_at = utcnow()
            await session.commit()
            return True

    async def add_message(
        self, *, conversation_id: str, user_id: str, role: str, content: str
    ) -> Message | None:
        async with self._sessions() as session:
            conversation = await session.scalar(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user_id,
                    Conversation.deleted_at.is_(None),
                )
            )
            if conversation is None:
                return None
            message = Message(
                id=new_id("msg"),
                conversation_id=conversation_id,
                role=role,
                content=content,
            )
            session.add(message)
            conversation.updated_at = utcnow()
            await session.commit()
            await session.refresh(message)
            return message
