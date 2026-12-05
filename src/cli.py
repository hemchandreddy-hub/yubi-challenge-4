"""End-to-end CLI runner for synthetic generation, parallel audit, and evaluation."""

from __future__ import annotations

import argparse
import asyncio
import os
import platform
import time
from pathlib import Path

from src.datagen.eval import evaluate_predictions, format_evaluation_report
from src.datagen.generator import SyntheticCallGenerator
from src.jobqueue.memory_queue import InMemoryCallQueue
from src.jobqueue.worker_pool import AuditWorkerPool
from src.models.ruleset import load_ruleset
from src.models.verdict import AuditVerdict
from src.rules.engine import RuleEngine
from src.storage.sqlite_store import SQLiteAuditStore

_DEFAULT_RULESET = Path(__file__).resolve().parent / "rules" / "ruleset_v1.json"


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = int(round((pct / 100.0) * (len(sorted_vals) - 1)))
    return sorted_vals[max(0, min(idx, len(sorted_vals) - 1))]


def _read_ram_gb() -> str:
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                return f"{kb / (1024 * 1024):.1f} GiB"
    return "unknown"


async def run_pipeline(
    num_calls: int,
    seed: int,
    workers: int,
    db_path: Path,
    ruleset_path: Path,
) -> int:
    """Generate synthetic calls, audit all 7 rules via queue+workers+SQLite, and report metrics."""
    if db_path.exists():
        db_path.unlink()
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{db_path}{suffix}")
        if sidecar.exists():
            sidecar.unlink()

    ruleset = load_ruleset(ruleset_path)
    generated = SyntheticCallGenerator(seed=seed, ruleset=ruleset).generate_dataset(
        num_calls=num_calls, split="mixed"
    )

    store = SQLiteAuditStore(db_path)
    queue = InMemoryCallQueue()
    pool = AuditWorkerPool(
        queue=queue,
        store=store,
        ruleset=ruleset,
        num_workers=workers,
    )

    t0 = time.perf_counter()
    await pool.start()
    try:
        for item in generated:
            _, inserted = store.ingest_call(item.call)
            if inserted:
                await queue.enqueue(item.call.call_id)
        await pool.drain(timeout=180.0)
    finally:
        await pool.stop()
    elapsed_s = time.perf_counter() - t0

    counts = store.counts()
    verdicts: list[AuditVerdict] = []
    missing_calls = 0
    for item in generated:
        v = store.get_verdict(item.call.call_id)
        if v is None:
            missing_calls += 1
        else:
            verdicts.append(v)
    store.close()

    print(
        f"Environment: Python {platform.python_version()}, "
        f"CPUs={os.cpu_count()}, RAM={_read_ram_gb()}, OS={platform.system()}"
    )
    print(
        f"Dataset: SYNTHETIC (seed={seed}, calls={len(generated)}, "
        f"workers={workers}, ruleset={ruleset.ruleset_version})"
    )
    print(f"Store counts: {counts}")
    if elapsed_s > 0:
        print(f"Throughput: {len(generated) / elapsed_s:.1f} calls/sec ({elapsed_s:.2f}s total)")

    if missing_calls > 0:
        print(f"ERROR: {missing_calls} calls did not produce verdicts (see dead_letters).")
        return 1

    # Measure single-call rule-engine CPU latency distribution for p50/p95/p99.
    engine = RuleEngine(ruleset)
    latencies_ms: list[float] = []
    for item in generated:
        s0 = time.perf_counter()
        engine.evaluate(item.call)
        latencies_ms.append((time.perf_counter() - s0) * 1000.0)
    latencies_ms.sort()
    print(
        "Per-call rule-engine latency (ms): "
        f"p50={_percentile(latencies_ms, 50):.3f}, "
        f"p95={_percentile(latencies_ms, 95):.3f}, "
        f"p99={_percentile(latencies_ms, 99):.3f}"
    )

    reports = evaluate_predictions(generated, verdicts)
    print(format_evaluation_report(reports))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Multilingual Voice-Agent Compliance CLI")
    parser.add_argument("--num-calls", type=int, default=300)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--db-path", type=Path, default=Path("data/cli_audit.db"))
    parser.add_argument("--ruleset", type=Path, default=_DEFAULT_RULESET)
    args = parser.parse_args()
    return asyncio.run(
        run_pipeline(
            num_calls=args.num_calls,
            seed=args.seed,
            workers=args.workers,
            db_path=args.db_path,
            ruleset_path=args.ruleset,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
