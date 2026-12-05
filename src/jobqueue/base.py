"""Abstract queue interface decoupling ingestion from worker dispatch."""

from __future__ import annotations

from abc import ABC, abstractmethod


class CallQueue(ABC):
    """Minimal async queue contract holding call_ids awaiting evaluation."""

    @abstractmethod
    async def enqueue(self, call_id: str) -> None:
        """Push a call_id onto the queue for worker execution."""

    @abstractmethod
    async def dequeue(self) -> str:
        """Pop the next call_id, waiting until one is available."""

    @abstractmethod
    def task_done(self) -> None:
        """Acknowledge completion of a dequeued call_id."""

    @abstractmethod
    def qsize(self) -> int:
        """Return approximate number of queued call_ids."""
