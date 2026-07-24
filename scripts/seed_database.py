from __future__ import annotations

import asyncio

from sqlalchemy import select

from forgeserve.auth.api_keys import display_prefix, generate_api_key, hash_api_key
from forgeserve.auth.permissions import ADMIN_SCOPES
from forgeserve.config import get_settings
from forgeserve.database.models import ApiKey, User, new_id
from forgeserve.database.session import create_database


async def seed() -> str | None:
    settings = get_settings()
    database = create_database(settings.database_url)
    try:
        await database.create_tables()
        async with database.session_factory() as session:
            user = await session.scalar(select(User).where(User.email == "demo@forgeserve.local"))
            if user is None:
                user = User(id=new_id("usr"), email="demo@forgeserve.local")
                session.add(user)
                await session.flush()
            existing = await session.scalar(
                select(ApiKey).where(
                    ApiKey.user_id == user.id,
                    ApiKey.name == "demo-admin",
                    ApiKey.is_active.is_(True),
                )
            )
            if existing is not None:
                return None
            raw = generate_api_key()
            session.add(
                ApiKey(
                    id=new_id("key"),
                    user_id=user.id,
                    name="demo-admin",
                    key_prefix=display_prefix(raw),
                    key_hash=hash_api_key(raw),
                    scopes=sorted(ADMIN_SCOPES),
                    rate_limit_per_minute=120,
                )
            )
            await session.commit()
            return raw
    finally:
        await database.close()


if __name__ == "__main__":
    key = asyncio.run(seed())
    if key is None:
        print("Demo user and key already exist; no new secret was created.")
    else:
        print("Created demo API key. Store it now; it cannot be recovered later:")
        print(key)
