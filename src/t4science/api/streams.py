"""Server-sent events."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi.responses import StreamingResponse


def event_stream(updates: AsyncIterator[Any]) -> StreamingResponse:
    """Send each update as JSON. None keeps the connection open."""

    async def stream() -> AsyncIterator[str]:
        async for update in updates:
            yield ": ok\n\n" if update is None else f"data: {json.dumps(update)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")
