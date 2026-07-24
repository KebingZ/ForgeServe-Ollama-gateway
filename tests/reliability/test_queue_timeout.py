import asyncio

import pytest

from forgeserve.errors import CapacityExceededError
from forgeserve.inference.scheduler import InferenceScheduler


@pytest.mark.reliability
@pytest.mark.asyncio
async def test_queued_request_times_out_predictably() -> None:
    scheduler = InferenceScheduler(
        max_concurrency=1,
        max_queue_size=1,
        queue_timeout_seconds=0.02,
    )
    entered = asyncio.Event()
    release = asyncio.Event()

    async def slow_request() -> None:
        async with scheduler.slot("slow"):
            entered.set()
            await release.wait()

    holder = asyncio.create_task(slow_request())
    await entered.wait()
    with pytest.raises(CapacityExceededError) as captured:
        async with scheduler.slot("queued"):
            pass
    assert captured.value.code == "inference_queue_timeout"
    release.set()
    await holder
