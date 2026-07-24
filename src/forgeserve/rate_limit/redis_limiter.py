from __future__ import annotations

import math
import time
from collections.abc import Awaitable
from typing import cast

from redis.asyncio import Redis
from redis.exceptions import RedisError

from forgeserve.auth.principal import Principal
from forgeserve.errors import DependencyUnavailableError, RateLimitExceededError
from forgeserve.rate_limit.limiter import InMemoryRateLimiter

TOKEN_BUCKET_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local capacity = tonumber(ARGV[2])
local refill = tonumber(ARGV[3])
local requested = tonumber(ARGV[4])
local ttl = tonumber(ARGV[5])

local values = redis.call('HMGET', key, 'tokens', 'updated_at')
local tokens = tonumber(values[1]) or capacity
local updated_at = tonumber(values[2]) or now
tokens = math.min(capacity, tokens + math.max(0, now - updated_at) * refill)

local allowed = 0
if tokens >= requested then
  tokens = tokens - requested
  allowed = 1
end

redis.call('HSET', key, 'tokens', tokens, 'updated_at', now)
redis.call('EXPIRE', key, ttl)
return {allowed, tostring(tokens)}
"""


def _redis_number(value: object) -> str:
    return value.decode("utf-8") if isinstance(value, bytes) else str(value)


class RedisRateLimiter:
    def __init__(
        self,
        redis: Redis,
        *,
        default_limit_per_minute: int,
        fail_open: bool = False,
    ) -> None:
        self._redis = redis
        self._default_limit = default_limit_per_minute
        self._fail_open = fail_open
        self._fallback = InMemoryRateLimiter(default_limit_per_minute)

    async def check(self, *, principal: Principal, operation: str) -> None:
        limit = principal.rate_limit_per_minute or self._default_limit
        refill = limit / 60.0
        key = f"forgeserve:rate:{principal.api_key_id}:{operation}"
        try:
            pending = self._redis.eval(
                TOKEN_BUCKET_SCRIPT,
                1,
                key,
                str(time.time()),
                str(limit),
                str(refill),
                "1",
                "120",
            )
            result = await cast(Awaitable[list[object]], pending)
        except RedisError as exc:
            if self._fail_open:
                await self._fallback.check(principal=principal, operation=operation)
                return
            raise DependencyUnavailableError(
                code="rate_limiter_unavailable",
                detail="Request admission is temporarily unavailable.",
            ) from exc

        allowed = int(_redis_number(result[0])) == 1
        remaining = max(0, math.floor(float(_redis_number(result[1]))))
        if not allowed:
            raise RateLimitExceededError(
                retry_after_seconds=max(1, math.ceil(1 / refill)),
                limit=limit,
                remaining=remaining,
            )
