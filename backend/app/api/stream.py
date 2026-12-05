"""GET /stream Server-Sent Events endpoint pushing live decisions as JSON."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

router = APIRouter(tags=["stream"])


@router.get("/stream")
async def stream_decisions(request: Request) -> StreamingResponse:
    """Stream every newly written decision immediately as an SSE JSON event."""
    settings = request.app.state.settings
    event_bus = request.app.state.event_bus
    heartbeat = settings.engine.sse.heartbeat_seconds

    async def _event_generator():
        async for chunk in event_bus.subscribe(heartbeat_seconds=heartbeat):
            if await request.is_disconnected():
                break
            yield chunk

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
