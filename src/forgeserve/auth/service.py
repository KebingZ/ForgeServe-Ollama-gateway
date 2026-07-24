from __future__ import annotations

import hmac
from datetime import UTC, datetime

from forgeserve.auth.api_keys import display_prefix, hash_api_key
from forgeserve.auth.principal import Principal
from forgeserve.auth.repository import ApiKeyRepository
from forgeserve.errors import AuthenticationError


class APIKeyAuthenticationService:
    def __init__(self, repository: ApiKeyRepository) -> None:
        self._repository = repository

    async def authenticate_api_key(self, raw_api_key: str) -> Principal:
        if not raw_api_key.startswith("fs_live_") or len(raw_api_key) < 32:
            raise self._invalid_key()

        supplied_hash = hash_api_key(raw_api_key)
        candidates = await self._repository.candidates_by_prefix(display_prefix(raw_api_key))
        matched = next(
            (
                (api_key, user)
                for api_key, user in candidates
                if hmac.compare_digest(api_key.key_hash, supplied_hash)
            ),
            None,
        )
        if matched is None:
            raise self._invalid_key()

        api_key, user = matched
        if not user.is_active:
            raise AuthenticationError(
                code="user_inactive",
                detail="The user associated with this API key is inactive.",
            )

        await self._repository.touch(api_key.id, datetime.now(UTC))
        return Principal(
            user_id=user.id,
            api_key_id=api_key.id,
            scopes=frozenset(api_key.scopes),
            rate_limit_per_minute=api_key.rate_limit_per_minute,
        )

    @staticmethod
    def _invalid_key() -> AuthenticationError:
        return AuthenticationError(
            code="invalid_api_key",
            detail="The supplied API key is invalid or has been revoked.",
        )
