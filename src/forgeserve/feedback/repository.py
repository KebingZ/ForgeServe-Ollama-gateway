from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from forgeserve.database.models import Feedback, InferenceRequest, new_id
from forgeserve.database.session import AsyncSessionFactory


class FeedbackRepository:
    def __init__(self, session_factory: AsyncSessionFactory) -> None:
        self._sessions = session_factory

    async def request_owner(self, request_id: str) -> str | None:
        async with self._sessions() as session:
            value = await session.scalar(
                select(InferenceRequest.user_id).where(InferenceRequest.id == request_id)
            )
            return str(value) if value is not None else None

    async def create(
        self,
        *,
        request_id: str,
        user_id: str,
        rating: str,
        reason: str | None,
        comment: str | None,
    ) -> Feedback | None:
        async with self._sessions() as session:
            feedback = Feedback(
                id=new_id("fb"),
                request_id=request_id,
                user_id=user_id,
                rating=rating,
                reason=reason,
                comment=comment,
            )
            session.add(feedback)
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                return None
            await session.refresh(feedback)
            return feedback
