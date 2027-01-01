"""Server-sent events."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi.responses import StreamingResponse


def event_stream(updates: AsyncIterator[Any], closing: asyncio.Event) -> StreamingResponse:
    """Send each update as JSON until the application closes. None keeps the connection open."""

    async def stream() -> AsyncIterator[str]:
        async for update in _until(closing, updates):
            yield ": ok\n\n" if update is None else f"data: {json.dumps(update)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


async def _until(closing: asyncio.Event, updates: AsyncIterator[Any]) -> AsyncIterator[Any]:
    """The updates, up to the event. A browser would otherwise hold the server open."""
    end = asyncio.ensure_future(closing.wait())
    following: asyncio.Future[Any] | None = None
    try:
        while True:
            following = asyncio.ensure_future(anext(updates))
            await asyncio.wait({end, following}, return_when=asyncio.FIRST_COMPLETED)
            if end.done():
                return
            try:
                update = following.result()
            except StopAsyncIteration:
                return
            yield update
    finally:
        end.cancel()
        if following is not None:
            following.cancel()
