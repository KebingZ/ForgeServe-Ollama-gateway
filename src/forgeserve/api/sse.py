"""Server-Sent Events encoding and lifecycle helpers."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import suppress

from fastapi import Request
from pydantic import BaseModel

# CROSS-LAYER: defined later in src/forgeserve/schemas/chat.py.
from forgeserve.schemas.chat import StreamEvent

SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


async def _next_event(iterator: AsyncIterator[StreamEvent]) -> StreamEvent:
    return await iterator.__anext__()


def encode_sse(
    *,
    event: str,
    data: BaseModel | dict[str, object],
    event_id: str | None = None,
    retry_ms: int | None = None,
) -> bytes:
    """Encode one SSE frame.

    Compact JSON reduces overhead while ``ensure_ascii=False`` preserves human
    readable Unicode. JSON removes embedded newlines, so every payload remains
    a single valid ``data:`` line.
    """

    payload = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
    json_data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    lines: list[str] = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    if retry_ms is not None:
        lines.append(f"retry: {retry_ms}")
    lines.extend((f"event: {event}", f"data: {json_data}", ""))
    return ("\n".join(lines) + "\n").encode("utf-8")


async def stream_sse(
    *,
    request: Request,
    source: AsyncIterator[StreamEvent],
    keepalive_seconds: float = 15.0,
) -> AsyncIterator[bytes]:
    """Encode a domain stream, send keepalives, and cleanly handle disconnects.

    A persistent ``anext`` task is used rather than ``asyncio.wait_for``.
    ``wait_for`` would cancel the underlying model generator every time a
    keepalive timeout elapsed.
    """

    iterator = source.__aiter__()
    next_event: asyncio.Task[StreamEvent] | None = asyncio.create_task(_next_event(iterator))

    try:
        while next_event is not None:
            if await request.is_disconnected():
                break

            done, _ = await asyncio.wait(
                {next_event},
                timeout=keepalive_seconds,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if not done:
                yield b": keep-alive\n\n"
                continue

            try:
                item = next_event.result()
            except StopAsyncIteration:
                next_event = None
                break

            yield encode_sse(
                event=item.event,
                data=item.data,
                event_id=item.event_id,
                retry_ms=item.retry_ms,
            )
            next_event = asyncio.create_task(_next_event(iterator))
    finally:
        if next_event is not None and not next_event.done():
            next_event.cancel()
            with suppress(asyncio.CancelledError):
                await next_event

        aclose = getattr(iterator, "aclose", None)
        if aclose is not None:
            await aclose()
