import pytest

from forgeserve.auth.principal import Principal
from forgeserve.errors import RateLimitExceededError
from forgeserve.rate_limit.limiter import InMemoryRateLimiter


@pytest.mark.asyncio
async def test_token_bucket_rejects_requests_after_capacity() -> None:
    limiter = InMemoryRateLimiter(default_limit_per_minute=2)
    principal = Principal(
        user_id="usr_1",
        api_key_id="key_1",
        scopes=frozenset(),
    )
    await limiter.check(principal=principal, operation="chat")
    await limiter.check(principal=principal, operation="chat")
    with pytest.raises(RateLimitExceededError) as captured:
        await limiter.check(principal=principal, operation="chat")
    assert captured.value.retry_after_seconds >= 1
