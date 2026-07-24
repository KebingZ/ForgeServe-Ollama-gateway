from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from forgeserve.database.models import InferenceRequest, utcnow
from forgeserve.database.session import AsyncSessionFactory


class InferenceRepository:
    def __init__(self, session_factory: AsyncSessionFactory) -> None:
        self._sessions = session_factory

    async def create(
        self,
        *,
        request_id: str,
        user_id: str,
        api_key_id: str,
        conversation_id: str | None,
        model_version: str,
        prompt_tokens: int,
    ) -> None:
        async with self._sessions() as session:
            session.add(
                InferenceRequest(
                    id=request_id,
                    user_id=user_id,
                    api_key_id=api_key_id,
                    conversation_id=conversation_id,
                    model_version=model_version,
                    status="queued",
                    prompt_tokens=prompt_tokens,
                )
            )
            await session.commit()

    async def owner(self, request_id: str) -> str | None:
        async with self._sessions() as session:
            value = await session.scalar(
                select(InferenceRequest.user_id).where(InferenceRequest.id == request_id)
            )
            return str(value) if value is not None else None

    async def mark_started(self, request_id: str, *, started_at: datetime | None = None) -> None:
        await self._update(
            request_id,
            status="running",
            started_at=started_at or utcnow(),
        )

    async def mark_first_token(self, request_id: str) -> None:
        async with self._sessions() as session:
            request = await session.get(InferenceRequest, request_id)
            if request is not None and request.first_token_at is None:
                request.first_token_at = utcnow()
                await session.commit()

    async def complete(
        self,
        request_id: str,
        *,
        response_text: str,
        completion_tokens: int,
        finish_reason: str,
    ) -> None:
        await self._update(
            request_id,
            status="completed",
            response_text=response_text,
            completion_tokens=completion_tokens,
            finish_reason=finish_reason,
            completed_at=utcnow(),
        )

    async def fail(self, request_id: str, *, error_code: str) -> None:
        await self._update(
            request_id,
            status="failed",
            error_code=error_code,
            finish_reason="error",
            completed_at=utcnow(),
        )

    async def mark_cancelled(self, request_id: str) -> None:
        await self._update(
            request_id,
            status="cancelled",
            finish_reason="cancelled",
            completed_at=utcnow(),
        )

    async def _update(self, request_id: str, **values: object) -> None:
        async with self._sessions() as session:
            request = await session.get(InferenceRequest, request_id)
            if request is None:
                return
            for name, value in values.items():
                setattr(request, name, value)
            await session.commit()
