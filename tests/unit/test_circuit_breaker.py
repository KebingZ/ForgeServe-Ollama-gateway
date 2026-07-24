import asyncio

import pytest

from forgeserve.errors import DependencyUnavailableError
from forgeserve.inference.circuit_breaker import CircuitBreaker, CircuitState


@pytest.mark.asyncio
async def test_circuit_opens_then_allows_one_recovery_probe() -> None:
    breaker = CircuitBreaker(failure_threshold=2, recovery_seconds=0.01)
    await breaker.before_call()
    await breaker.record_failure()
    await breaker.before_call()
    await breaker.record_failure()
    assert breaker.state == CircuitState.OPEN
    with pytest.raises(DependencyUnavailableError):
        await breaker.before_call()
    await asyncio.sleep(0.02)
    await breaker.before_call()
    assert breaker.state == CircuitState.HALF_OPEN
    await breaker.record_success()
    assert breaker.state == CircuitState.CLOSED
