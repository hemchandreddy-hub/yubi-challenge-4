"""Invariants I1-I3 (no drops, no double processing, determinism)."""

from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path

from src.datagen.generator import SyntheticCallGenerator
from src.jobqueue.memory_queue import InMemoryCallQueue
from src.jobqueue.worker_pool import AuditWorkerPool, evaluate_call_worker
from src.models.call import CallTranscript
from src.models.ruleset import load_ruleset
from src.rules.engine import RuleEngine
from src.storage.sqlite_store import SQLiteAuditStore

RULESET_PATH = Path(__file__).resolve().parents[2] / "src" / "rules" / "ruleset_v1.json"


def _fail_poison_call_worker(
    call_json: str,
    ruleset_json: str,
    disabled_rules: tuple[str, ...] = (),
) -> str:
    """Top-level picklable worker that fails deterministically on one specific call_id."""
    call = CallTranscript.model_validate_json(call_json)
    if call.call_id == "i1-poison":
        raise RuntimeError("Deliberate deterministic failure for I1 test")
    return evaluate_call_worker(call_json, ruleset_json, disabled_rules)


def test_i1_no_drops(tmp_path: Path) -> None:
    """I1: Every ingested call ends with 1 verdict or 1 dead-letter record and 0 pending."""
    ruleset = load_ruleset(RULESET_PATH)
    gen = SyntheticCallGenerator(seed=11)
    good_calls = [
        gen.generate_call(f"i1-{i}", scenario=sc, lang="en").call
        for i, sc in enumerate(["compliant", "R1", "R2", "R4", "R5"])
    ]
    poison_call = gen.generate_call("i1-poison", scenario="compliant", lang="en").call
    all_calls = [*good_calls, poison_call]

    store = SQLiteAuditStore(tmp_path / "i1.db")
    queue = InMemoryCallQueue()

    async def run() -> None:
        pool = AuditWorkerPool(
            queue=queue,
            store=store,
            ruleset=ruleset,
            num_workers=2,
            max_attempts=2,
            worker_fn=_fail_poison_call_worker,
        )
        await pool.start()
        try:
            for call in all_calls:
                _, inserted = store.ingest_call(call)
                if inserted:
                    await queue.enqueue(call.call_id)
            await pool.drain(timeout=15.0)
        finally:
            await pool.stop()

    try:
        asyncio.run(run())
        counts = store.counts()
        assert counts["calls"] == len(all_calls)
        assert counts["verdicts"] + counts["dead_letters"] == len(all_calls)
        assert counts["verdicts"] == len(good_calls)
        assert counts["dead_letters"] == 1
        assert counts["pending"] == 0
        assert store.get_dead_letter("i1-poison") is not None
    finally:
        store.close()


def test_i2_no_double_processing(tmp_path: Path) -> None:
    """I2: Duplicate ingest and retry queueing never produce two verdicts for one call_id."""
    ruleset = load_ruleset(RULESET_PATH)
    call = SyntheticCallGenerator(seed=22).generate_call("i2-dup", scenario="R4", lang="en").call
    db_path = tmp_path / "i2.db"
    store = SQLiteAuditStore(db_path)
    queue = InMemoryCallQueue()

    async def run() -> None:
        pool = AuditWorkerPool(
            queue=queue,
            store=store,
            ruleset=ruleset,
            num_workers=2,
        )
        await pool.start()
        try:
            _, first_new = store.ingest_call(call)
            _, second_new = store.ingest_call(call)
            assert first_new is True
            assert second_new is False

            # Intentionally enqueue twice to simulate duplicate queue delivery/retry.
            await queue.enqueue(call.call_id)
            await queue.enqueue(call.call_id)
            await pool.drain(timeout=15.0)
        finally:
            await pool.stop()

    try:
        asyncio.run(run())
        verdict = store.get_verdict("i2-dup")
        assert verdict is not None
        # Repeated direct save_verdict must remain idempotent as well.
        assert store.save_verdict(verdict) is False

        conn = sqlite3.connect(str(db_path))
        try:
            row_count = conn.execute(
                "SELECT COUNT(*) FROM verdicts WHERE call_id = ?", ("i2-dup",)
            ).fetchone()[0]
        finally:
            conn.close()

        assert row_count == 1
        assert store.counts() == {"calls": 1, "verdicts": 1, "dead_letters": 0, "pending": 0}
    finally:
        store.close()


def test_i3_determinism() -> None:
    """I3: Same call + same ruleset_version yields identical AuditVerdict across fresh engines."""
    ruleset = load_ruleset(RULESET_PATH)
    items = SyntheticCallGenerator(seed=99).generate_dataset(num_calls=34, split="mixed")
    assert len(items) == 34

    for item in items:
        engine_a = RuleEngine(ruleset)
        engine_b = RuleEngine(ruleset)
        verdict_a = engine_a.evaluate(item.call)
        verdict_b = engine_b.evaluate(item.call)
        assert verdict_a == verdict_b
