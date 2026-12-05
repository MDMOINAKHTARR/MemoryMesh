"""Thread-safe Server-Sent Events pub/sub bus for pushing live decisions."""

from __future__ import annotations

import asyncio
import json
import threading
from typing import AsyncIterator

from app.store.models import Decision, ReviewItem


class DecisionEventBus:
    """In-process pub/sub bus broadcasting Decision and Recheck records to SSE subscribers."""

    def __init__(self, max_queue_size: int) -> None:
        self._max_queue_size = max_queue_size
        self._lock = threading.Lock()
        self._subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]] = []

    @property
    def subscriber_count(self) -> int:
        """Return the number of active connected SSE subscribers."""
        with self._lock:
            return len(self._subscribers)

    @staticmethod
    def format_sse(decision: Decision) -> str:
        """Format a Decision model as a standard SSE frame."""
        payload = json.dumps(decision.model_dump(mode="json"), sort_keys=True)
        return f"event: decision\nid: {decision.id}\ndata: {payload}\n\n"

    @staticmethod
    def format_recheck_sse(review_item: ReviewItem) -> str:
        """Format a dependency RECHECK ReviewItem as a standard SSE frame."""
        payload = json.dumps(review_item.model_dump(mode="json"), sort_keys=True)
        return f"event: recheck\nid: {review_item.id}\ndata: {payload}\n\n"

    def _broadcast(self, frame: str) -> int:
        delivered = 0
        with self._lock:
            targets = list(self._subscribers)
        for loop, queue in targets:
            if loop.is_closed():
                continue

            def _enqueue(q: asyncio.Queue[str] = queue, msg: str = frame) -> None:
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                try:
                    q.put_nowait(msg)
                except asyncio.QueueFull:
                    pass

            loop.call_soon_threadsafe(_enqueue)
            delivered += 1
        return delivered

    def publish(self, decision: Decision) -> int:
        """Broadcast a Decision to all active SSE subscribers from any thread."""
        return self._broadcast(self.format_sse(decision))

    def publish_recheck(self, review_item: ReviewItem) -> int:
        """Broadcast a dependency RECHECK event to all active SSE subscribers."""
        return self._broadcast(self.format_recheck_sse(review_item))

    async def subscribe(self, heartbeat_seconds: float) -> AsyncIterator[str]:
        """Yield SSE frames as decisions are published, with periodic keepalive comments."""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=self._max_queue_size)
        entry = (loop, queue)
        with self._lock:
            self._subscribers.append(entry)
        try:
            yield ": connected\n\n"
            while True:
                try:
                    frame = await asyncio.wait_for(
                        queue.get(), timeout=heartbeat_seconds
                    )
                    yield frame
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            with self._lock:
                if entry in self._subscribers:
                    self._subscribers.remove(entry)
