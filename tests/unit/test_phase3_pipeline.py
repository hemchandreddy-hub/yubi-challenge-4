"""Unit and integration tests for Phase 3 queue, worker pool, SQLite store, and API."""

from __future__ import annotations

import asyncio
import os
import signal
import time
from pathlib import Path

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.datagen.generator import SyntheticCallGenerator
from src.jobqueue.memory_queue import InMemoryCallQueue
from src.jobqueue.worker_pool import AuditWorkerPool, evaluate_call_worker
from src.models.ruleset import load_ruleset
from src.models.verdict import VerdictStatus
from src.storage.sqlite_store import SQLiteAuditStore

RULESET_PATH = Path(__file__).resolve().parents[2] / "src" / "rules" / "ruleset_v1.json"


def _always_fail_worker(
    call_json: str,
    ruleset_json: str,
    disabled_rules: tuple[str, ...] = (),
) -> str:
    """Deliberately failing picklable worker for dead-letter retry testing."""
    raise RuntimeError("deliberate worker failure")


def _sleep_once_then_eval_worker(
    call_json: str,
    ruleset_json: str,
    disabled_rules: tuple[str, ...] = (),
) -> str:
    """Top-level picklable worker that blocks once when marker file exists so a test can SIGKILL it."""
    marker_dir = Path(os.environ["YUBI_TEST_KILL_DIR"])
    pid_file = marker_dir / "target.pid"
    if not pid_file.exists():
        pid_file.write_text(str(os.getpid()), encoding="utf-8")
        # Wait long enough for the parent test to send SIGKILL to this worker.
        time.sleep(5.0)
    return evaluate_call_worker(call_json, ruleset_json, disabled_rules)


def test_sqlite_store_ingest_and_verdict_idempotency(tmp_path: Path) -> None:
    db_path = tmp_path / "store.db"
    store = SQLiteAuditStore(db_path)
    try:
        call = SyntheticCallGenerator(seed=10).generate_call("c-dup", scenario="R5", lang="en").call
        status_1, is_new_1 = store.ingest_call(call)
        status_2, is_new_2 = store.ingest_call(call)
        assert (status_1, is_new_1) == ("PENDING", True)
        assert (status_2, is_new_2) == ("PENDING", False)
        assert store.counts()["calls"] == 1
    finally:
        store.close()


def _wait_until_idle(client: TestClient, expected_calls: int, timeout: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        health = client.get("/health").json()
        counts = health["counts"]
        if counts["calls"] >= expected_calls and counts["pending"] == 0:
            return health
        time.sleep(0.05)
    raise TimeoutError(f"Timed out waiting for API pool to finish: {client.get('/health').json()}")


def test_api_ingest_dedup_verdict_lookup_and_health(tmp_path: Path) -> None:
    db_path = tmp_path / "api.db"
    app = create_app(
        db_path=db_path,
        ruleset_path=RULESET_PATH,
        num_workers=2,
        disabled_rules=("R1", "R4"),
    )
    gen = SyntheticCallGenerator(seed=11)
    r5_call = gen.generate_call("api-r5", scenario="R5", lang="en").call
    ok_call = gen.generate_call("api-ok", scenario="compliant", lang="en").call

    with TestClient(app) as client:
        r1 = client.post("/calls", json=r5_call.model_dump())
        assert r1.status_code == 202
        assert r1.json()["duplicate"] is False

        # Duplicate call_id submission must not re-enqueue or create a second verdict.
        r1_dup = client.post("/calls", json=r5_call.model_dump())
        assert r1_dup.status_code == 202
        assert r1_dup.json()["duplicate"] is True

        r2 = client.post("/calls", json=ok_call.model_dump())
        assert r2.status_code == 202

        health = _wait_until_idle(client, expected_calls=2)

        v1 = client.get("/verdicts/api-r5")
        assert v1.status_code == 200
        assert v1.json()["verdict"] == VerdictStatus.VIOLATION.value
        assert [v["rule_id"] for v in v1.json()["violations"]] == ["R5"]

        v2 = client.get("/verdicts/api-ok")
        assert v2.status_code == 200
        assert v2.json()["verdict"] == VerdictStatus.COMPLIANT.value

        missing = client.get("/verdicts/does-not-exist")
        assert missing.status_code == 404

        assert health["status"] == "ok"
        assert health["counts"] == {
            "calls": 2,
            "verdicts": 2,
            "dead_letters": 0,
            "pending": 0,
        }


def test_worker_exception_routes_to_dead_letter_after_retries(tmp_path: Path) -> None:
    db_path = tmp_path / "dlq.db"
    ruleset = load_ruleset(RULESET_PATH)
    store = SQLiteAuditStore(db_path)
    queue = InMemoryCallQueue()
    call = SyntheticCallGenerator(seed=5).generate_call("dlq-1", scenario="compliant").call
    store.ingest_call(call)

    async def run_failing_pool() -> None:
        pool = AuditWorkerPool(
            queue=queue,
            store=store,
            ruleset=ruleset,
            num_workers=1,
            max_attempts=3,
            worker_fn=_always_fail_worker,
        )
        await pool.start()
        try:
            await pool.drain(timeout=10.0)
        finally:
            await pool.stop()

    try:
        asyncio.run(run_failing_pool())
        assert store.counts() == {"calls": 1, "verdicts": 0, "dead_letters": 1, "pending": 0}
    finally:
        store.close()

    app = create_app(db_path=db_path, ruleset_path=RULESET_PATH, num_workers=1)
    with TestClient(app) as client:
        v_resp = client.get("/verdicts/dlq-1")
        assert v_resp.status_code == 422
        body = v_resp.json()
        assert body["detail"] == "call_dead_lettered"
        assert body["dead_letter"]["attempts"] == 3
        assert "RuntimeError: deliberate worker failure" in body["dead_letter"]["error"]


def test_worker_kill_triggers_broken_process_pool_recovery_without_data_loss(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("YUBI_TEST_KILL_DIR", str(tmp_path))
    db_path = tmp_path / "crash.db"
    ruleset = load_ruleset(RULESET_PATH)
    store = SQLiteAuditStore(db_path)
    queue = InMemoryCallQueue()
    call = SyntheticCallGenerator(seed=9).generate_call("crash-1", scenario="R5", lang="en").call
    store.ingest_call(call)

    async def scenario() -> None:
        pool = AuditWorkerPool(
            queue=queue,
            store=store,
            ruleset=ruleset,
            num_workers=2,
            disabled_rules=("R1", "R4"),
            worker_fn=_sleep_once_then_eval_worker,
        )
        await pool.start()
        try:
            pid_file = tmp_path / "target.pid"
            deadline = asyncio.get_running_loop().time() + 5.0
            while not pid_file.exists():
                if asyncio.get_running_loop().time() > deadline:
                    raise TimeoutError("Worker never wrote target.pid")
                await asyncio.sleep(0.02)

            victim_pid = int(pid_file.read_text(encoding="utf-8"))
            os.kill(victim_pid, signal.SIGKILL)
            await pool.drain(timeout=10.0)
        finally:
            await pool.stop()

    try:
        asyncio.run(scenario())
        verdict = store.get_verdict("crash-1")
        assert verdict is not None
        assert verdict.verdict == VerdictStatus.VIOLATION
        assert [v.rule_id for v in verdict.violations] == ["R5"]
        assert store.counts() == {"calls": 1, "verdicts": 1, "dead_letters": 0, "pending": 0}
    finally:
        store.close()
