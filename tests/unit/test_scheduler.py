import asyncio

import pytest

from forgeserve.errors import CapacityExceededError
from forgeserve.inference.scheduler import InferenceScheduler


@pytest.mark.asyncio
async def test_scheduler_rejects_when_capacity_and_queue_are_full() -> None:
    scheduler = InferenceScheduler(
        max_concurrency=1,
        max_queue_size=0,
        queue_timeout_seconds=1,
    )
    entered = asyncio.Event()
    release = asyncio.Event()

    async def holder() -> None:
        async with scheduler.slot("req_1"):
            entered.set()
            await release.wait()

    task = asyncio.create_task(holder())
    await entered.wait()
    with pytest.raises(CapacityExceededError):
        async with scheduler.slot("req_2"):
            pass
    release.set()
    await task
