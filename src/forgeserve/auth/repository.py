from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from forgeserve.database.models import ApiKey, User
from forgeserve.database.session import AsyncSessionFactory


class ApiKeyRepository:
    def __init__(self, session_factory: AsyncSessionFactory) -> None:
        self._sessions = session_factory

    async def candidates_by_prefix(self, prefix: str) -> list[tuple[ApiKey, User]]:
        async with self._sessions() as session:
            result = await session.execute(
                select(ApiKey, User)
                .join(User, User.id == ApiKey.user_id)
                .where(ApiKey.key_prefix == prefix, ApiKey.is_active.is_(True))
            )
            return list(result.tuples().all())

    async def touch(self, api_key_id: str, used_at: datetime) -> None:
        async with self._sessions() as session:
            api_key = await session.get(ApiKey, api_key_id)
            if api_key is not None:
                api_key.last_used_at = used_at
                await session.commit()
