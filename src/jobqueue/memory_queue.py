"""Default in-process asyncio.Queue implementation of CallQueue."""

from __future__ import annotations

import asyncio

from src.jobqueue.base import CallQueue


class InMemoryCallQueue(CallQueue):
    """In-process async queue; swap for Redis/Kafka behind CallQueue at scale."""

    def __init__(self, maxsize: int = 0) -> None:
        self._queue: asyncio.Queue[str] = asyncio.Queue(maxsize=maxsize)

    async def enqueue(self, call_id: str) -> None:
        await self._queue.put(call_id)

    async def dequeue(self) -> str:
        return await self._queue.get()

    def task_done(self) -> None:
        self._queue.task_done()

    def qsize(self) -> int:
        return self._queue.qsize()
