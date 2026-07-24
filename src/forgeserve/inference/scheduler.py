from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from forgeserve.errors import CapacityExceededError


class InferenceScheduler:
    """Bounded single-process admission control for expensive model requests."""

    def __init__(
        self,
        *,
        max_concurrency: int,
        max_queue_size: int,
        queue_timeout_seconds: float,
    ) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._max_queue_size = max_queue_size
        self._queue_timeout = queue_timeout_seconds
        self._waiting = 0
        self._tasks: dict[str, asyncio.Task[object]] = {}
        self._lock = asyncio.Lock()

    @property
    def waiting(self) -> int:
        return self._waiting

    @property
    def active(self) -> int:
        return sum(1 for task in self._tasks.values() if not task.done()) - self._waiting

    @asynccontextmanager
    async def slot(self, request_id: str) -> AsyncIterator[float]:
        current = asyncio.current_task()
        if current is None:
            raise RuntimeError("Inference scheduling requires an asyncio task")

        started_waiting = time.monotonic()
        counted_as_waiting = False
        acquired = False
        async with self._lock:
            if self._semaphore.locked():
                if self._waiting >= self._max_queue_size:
                    raise CapacityExceededError()
                self._waiting += 1
                counted_as_waiting = True
            self._tasks[request_id] = current

        try:
            try:
                await asyncio.wait_for(
                    self._semaphore.acquire(),
                    timeout=self._queue_timeout,
                )
                acquired = True
            except TimeoutError as exc:
                raise CapacityExceededError(
                    code="inference_queue_timeout",
                    detail="The request waited too long for inference capacity.",
                ) from exc
            finally:
                if counted_as_waiting:
                    async with self._lock:
                        self._waiting -= 1

            yield time.monotonic() - started_waiting
        finally:
            async with self._lock:
                self._tasks.pop(request_id, None)
            if acquired:
                self._semaphore.release()

    async def cancel(self, request_id: str) -> bool:
        async with self._lock:
            task = self._tasks.get(request_id)
            if task is None or task.done():
                return False
            task.cancel()
            return True
