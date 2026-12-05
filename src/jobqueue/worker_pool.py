"""Stateless multiprocessing worker and crash-safe coordinator pool."""

from __future__ import annotations

import asyncio
import multiprocessing
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

from src.jobqueue.base import CallQueue
from src.models.call import CallTranscript
from src.models.ruleset import RuleSetting, RulesetConfig
from src.models.verdict import AuditVerdict, DeadLetterRecord
from src.rules.engine import RuleEngine
from src.storage.sqlite_store import SQLiteAuditStore


def evaluate_call_worker(
    call_json: str,
    ruleset_json: str,
    disabled_rules: tuple[str, ...] = (),
) -> str:
    """Pure top-level worker entrypoint (no DB handles; picklable under spawn/fork)."""
    call = CallTranscript.model_validate_json(call_json)
    ruleset = RulesetConfig.model_validate_json(ruleset_json)
    if disabled_rules:
        updated_rules = {
            rid: (
                RuleSetting(enabled=False, severity=cfg.severity)
                if rid in disabled_rules
                else cfg
            )
            for rid, cfg in ruleset.rules.items()
        }
        ruleset = ruleset.model_copy(update={"rules": updated_rules})
    verdict = RuleEngine(ruleset=ruleset).evaluate(call)
    return verdict.model_dump_json()


class AuditWorkerPool:
    """Asyncio coordinator dispatching calls to ProcessPoolExecutor with I1/I2/I8 safety."""

    def __init__(
        self,
        queue: CallQueue,
        store: SQLiteAuditStore,
        ruleset: RulesetConfig,
        num_workers: int = 2,
        max_attempts: int = 3,
        max_crash_recoveries: int = 10,
        disabled_rules: tuple[str, ...] = (),
        worker_fn: Callable[[str, str, tuple[str, ...]], str] = evaluate_call_worker,
    ) -> None:
        if num_workers < 1:
            raise ValueError("num_workers must be >= 1")
        self._queue = queue
        self._store = store
        self._ruleset = ruleset
        self._ruleset_json = ruleset.model_dump_json()
        self._num_workers = num_workers
        self._max_attempts = max_attempts
        self._max_crash_recoveries = max_crash_recoveries
        self._disabled_rules = disabled_rules
        self._worker_fn = worker_fn

        self._pool: ProcessPoolExecutor | None = None
        self._tasks: list[asyncio.Task[None]] = []
        self._recovery_lock = asyncio.Lock()
        self._stopping = False
        self._crash_count = 0

    async def start(self) -> None:
        self._stopping = False
        self._pool = ProcessPoolExecutor(
            max_workers=self._num_workers,
            mp_context=multiprocessing.get_context("spawn"),
        )
        # Recover any unfinished calls left by a prior process crash (I8).
        for call_id in self._store.pending_call_ids():
            await self._queue.enqueue(call_id)
        self._tasks = [
            asyncio.create_task(self._worker_loop(), name=f"audit-worker-{i}")
            for i in range(self._num_workers)
        ]

    async def stop(self) -> None:
        self._stopping = True
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        if self._pool is not None:
            self._pool.shutdown(wait=True, cancel_futures=True)
            self._pool = None

    async def drain(self, timeout: float = 15.0) -> None:
        """Wait until all persisted calls reach DONE or DEAD_LETTER."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            if self._store.counts()["pending"] == 0 and self._queue.qsize() == 0:
                return
            await asyncio.sleep(0.02)
        raise TimeoutError(
            f"Timed out waiting for worker pool to drain: {self._store.counts()}"
        )

    async def _replace_broken_pool(self, failed_pool: ProcessPoolExecutor) -> None:
        async with self._recovery_lock:
            if self._pool is failed_pool:
                failed_pool.shutdown(wait=False, cancel_futures=True)
                self._pool = ProcessPoolExecutor(
                    max_workers=self._num_workers,
                    mp_context=multiprocessing.get_context("spawn"),
                )

    async def _worker_loop(self) -> None:
        loop = asyncio.get_running_loop()
        while not self._stopping:
            try:
                call_id = await self._queue.dequeue()
            except asyncio.CancelledError:
                return

            claimed = self._store.claim_for_processing(call_id)
            if claimed is None:
                self._queue.task_done()
                continue

            call, attempts = claimed
            pool = self._pool
            if pool is None:
                self._store.requeue_for_retry(call_id, reset_attempt=True)
                self._queue.task_done()
                return

            try:
                verdict_json = await loop.run_in_executor(
                    pool,
                    self._worker_fn,
                    call.model_dump_json(),
                    self._ruleset_json,
                    self._disabled_rules,
                )
                verdict = AuditVerdict.model_validate_json(verdict_json)
                self._store.save_verdict(verdict)
            except BrokenProcessPool as exc:
                self._crash_count += 1
                await self._replace_broken_pool(pool)
                if self._crash_count <= self._max_crash_recoveries:
                    # Worker died mid-call; reset attempt count and re-enqueue (I8).
                    self._store.requeue_for_retry(call_id, reset_attempt=True)
                    await self._queue.enqueue(call_id)
                else:
                    self._store.save_dead_letter(
                        DeadLetterRecord(
                            call_id=call_id,
                            error=f"BrokenProcessPool: {exc}",
                            raw_payload=call.model_dump_json(),
                            attempts=attempts,
                        )
                    )
            except Exception as exc:
                if attempts < self._max_attempts:
                    self._store.requeue_for_retry(call_id, reset_attempt=False)
                    await self._queue.enqueue(call_id)
                else:
                    self._store.save_dead_letter(
                        DeadLetterRecord(
                            call_id=call_id,
                            error=f"{type(exc).__name__}: {exc}",
                            raw_payload=call.model_dump_json(),
                            attempts=attempts,
                        )
                    )
            finally:
                self._queue.task_done()
