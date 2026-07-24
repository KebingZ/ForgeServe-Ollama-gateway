from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass
from typing import Protocol

from forgeserve.auth.principal import Principal
from forgeserve.errors import RateLimitExceededError


class RateLimiter(Protocol):
    async def check(self, *, principal: Principal, operation: str) -> None: ...


@dataclass(slots=True)
class _Bucket:
    tokens: float
    updated_at: float


class InMemoryRateLimiter:
    """Process-local token bucket used by tests and explicit fallback mode."""

    def __init__(self, default_limit_per_minute: int) -> None:
        self._default_limit = default_limit_per_minute
        self._buckets: dict[str, _Bucket] = {}
        self._lock = asyncio.Lock()

    async def check(self, *, principal: Principal, operation: str) -> None:
        limit = principal.rate_limit_per_minute or self._default_limit
        now = time.monotonic()
        key = f"{principal.api_key_id}:{operation}"
        refill_per_second = limit / 60.0

        async with self._lock:
            bucket = self._buckets.setdefault(key, _Bucket(float(limit), now))
            bucket.tokens = min(
                float(limit),
                bucket.tokens + (now - bucket.updated_at) * refill_per_second,
            )
            bucket.updated_at = now
            if bucket.tokens >= 1:
                bucket.tokens -= 1
                return
            retry_after = max(1, math.ceil((1 - bucket.tokens) / refill_per_second))

        raise RateLimitExceededError(
            retry_after_seconds=retry_after,
            limit=limit,
            remaining=0,
        )
