from __future__ import annotations

import argparse
import asyncio

from sqlalchemy import select

from forgeserve.auth.api_keys import display_prefix, generate_api_key, hash_api_key
from forgeserve.auth.permissions import ADMIN_SCOPES, DEFAULT_SCOPES
from forgeserve.config import get_settings
from forgeserve.database.models import ApiKey, User, new_id
from forgeserve.database.session import create_database


async def create_key(
    *, email: str, name: str, admin: bool, rate_limit: int | None
) -> tuple[str, str]:
    database = create_database(get_settings().database_url)
    try:
        async with database.session_factory() as session:
            user = await session.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(id=new_id("usr"), email=email)
                session.add(user)
                await session.flush()

            raw_key = generate_api_key()
            api_key = ApiKey(
                id=new_id("key"),
                user_id=user.id,
                name=name,
                key_prefix=display_prefix(raw_key),
                key_hash=hash_api_key(raw_key),
                scopes=sorted(ADMIN_SCOPES if admin else DEFAULT_SCOPES),
                rate_limit_per_minute=rate_limit,
            )
            session.add(api_key)
            await session.commit()
            return api_key.id, raw_key
    finally:
        await database.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a ForgeServe API key")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="local-development")
    parser.add_argument("--admin", action="store_true")
    parser.add_argument("--rate-limit", type=int)
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    key_id, raw = asyncio.run(
        create_key(
            email=args.email,
            name=args.name,
            admin=args.admin,
            rate_limit=args.rate_limit,
        )
    )
    print(f"Created API key {key_id}")
    print("Store this value now; it cannot be recovered later:")
    print(raw)
