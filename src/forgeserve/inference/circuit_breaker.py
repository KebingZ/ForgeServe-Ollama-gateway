from __future__ import annotations

import asyncio
import time
from enum import StrEnum

from forgeserve.errors import DependencyUnavailableError


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Concurrency-safe circuit breaker around one model server."""

    def __init__(self, *, failure_threshold: int = 5, recovery_seconds: float = 30.0) -> None:
        self._threshold = failure_threshold
        self._recovery_seconds = recovery_seconds
        self._state = CircuitState.CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self._half_open_probe_running = False
        self._lock = asyncio.Lock()

    @property
    def state(self) -> CircuitState:
        return self._state

    async def before_call(self) -> None:
        async with self._lock:
            if self._state == CircuitState.CLOSED:
                return
            if self._state == CircuitState.OPEN:
                if time.monotonic() - self._opened_at < self._recovery_seconds:
                    raise self._unavailable()
                self._state = CircuitState.HALF_OPEN
            if self._half_open_probe_running:
                raise self._unavailable()
            self._half_open_probe_running = True

    async def record_success(self) -> None:
        async with self._lock:
            self._state = CircuitState.CLOSED
            self._failures = 0
            self._half_open_probe_running = False

    async def record_failure(self) -> None:
        async with self._lock:
            self._half_open_probe_running = False
            self._failures += 1
            if self._state == CircuitState.HALF_OPEN or self._failures >= self._threshold:
                self._state = CircuitState.OPEN
                self._opened_at = time.monotonic()

    @staticmethod
    def _unavailable() -> DependencyUnavailableError:
        return DependencyUnavailableError(
            code="model_circuit_open",
            detail="The model server is temporarily unavailable after repeated failures.",
        )
