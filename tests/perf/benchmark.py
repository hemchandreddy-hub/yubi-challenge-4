"""End-to-end all-7-rule benchmark: throughput, latencies, and train/holdout P/R."""

from __future__ import annotations

import argparse
import asyncio
import os
import platform
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.datagen.eval import evaluate_predictions, format_evaluation_report
from src.datagen.generator import SyntheticCallGenerator
from src.jobqueue.memory_queue import InMemoryCallQueue
from src.jobqueue.worker_pool import AuditWorkerPool
from src.models.ruleset import load_ruleset
from src.models.verdict import AuditVerdict
from src.rules.engine import RuleEngine
from src.storage.sqlite_store import SQLiteAuditStore

RULESET_PATH = Path(__file__).resolve().parents[2] / "src" / "rules" / "ruleset_v1.json"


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
                return f"{int(line.split()[1]) / (1024 * 1024):.1f} GiB"
    return "unknown"


async def _measure_pool_throughput(
    num_calls: int, seed: int, workers: int, db_path: Path
) -> tuple[float, list[AuditVerdict], list]:
    ruleset = load_ruleset(RULESET_PATH)
    generated = SyntheticCallGenerator(seed=seed, ruleset=ruleset).generate_dataset(
        num_calls=num_calls, split="mixed"
    )
    store = SQLiteAuditStore(db_path)
    queue = InMemoryCallQueue()
    pool = AuditWorkerPool(queue=queue, store=store, ruleset=ruleset, num_workers=workers)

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
    if counts["dead_letters"] > 0 or counts["verdicts"] != len(generated):
        store.close()
        raise RuntimeError(f"Benchmark failed: incomplete or dead-lettered calls: {counts}")

    verdicts = [store.get_verdict(item.call.call_id) for item in generated]
    store.close()
    assert all(v is not None for v in verdicts)
    return elapsed_s, [v for v in verdicts if v is not None], generated


def _measure_api_e2e_latencies(num_api_calls: int, seed: int, workers: int, db_path: Path) -> list[float]:
    generated = SyntheticCallGenerator(seed=seed + 1).generate_dataset(
        num_calls=num_api_calls, split="mixed"
    )
    app = create_app(db_path=db_path, ruleset_path=RULESET_PATH, num_workers=workers)
    latencies_ms: list[float] = []
    with TestClient(app) as client:
        for item in generated:
            t0 = time.perf_counter()
            post_resp = client.post("/calls", json=item.call.model_dump())
            if post_resp.status_code != 202:
                raise RuntimeError(f"POST /calls failed: {post_resp.text}")
            while True:
                get_resp = client.get(f"/verdicts/{item.call.call_id}")
                if get_resp.status_code == 200:
                    break
                if get_resp.status_code == 422:
                    raise RuntimeError(f"API call dead-lettered: {get_resp.text}")
                time.sleep(0.005)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    return sorted(latencies_ms)


def run_benchmark(num_calls: int = 3000, api_calls: int = 100, workers: int = 2, seed: int = 42) -> int:
    ruleset = load_ruleset(RULESET_PATH)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        elapsed_s, verdicts, generated = asyncio.run(
            _measure_pool_throughput(num_calls, seed, workers, tmp_dir / "pool.db")
        )
        engine = RuleEngine(ruleset)
        cpu_latencies_ms = []
        for item in generated:
            s0 = time.perf_counter()
            engine.evaluate(item.call)
            cpu_latencies_ms.append((time.perf_counter() - s0) * 1000.0)
        cpu_latencies_ms.sort()

        api_latencies_ms = _measure_api_e2e_latencies(
            api_calls, seed, workers, tmp_dir / "api.db"
        )

    print(
        f"Environment: Python {platform.python_version()}, OS={platform.system()} "
        f"{platform.machine()}, CPUs={os.cpu_count()}, RAM={_read_ram_gb()}, workers={workers}"
    )
    print(
        f"Data: SYNTHETIC (seed={seed}, pool_calls={len(generated)}, "
        f"api_e2e_calls={api_calls}, ruleset={ruleset.ruleset_version})"
    )
    print(
        f"Batch throughput (queue + workers + SQLite): "
        f"{len(generated) / elapsed_s:.1f} calls/sec ({elapsed_s:.2f}s total)"
    )
    print(
        f"RuleEngine CPU latency (ms, n={len(generated)}): "
        f"p50={_percentile(cpu_latencies_ms, 50):.3f}, "
        f"p95={_percentile(cpu_latencies_ms, 95):.3f}, "
        f"p99={_percentile(cpu_latencies_ms, 99):.3f}"
    )
    print(
        f"API end-to-end POST->GET latency (ms, n={api_calls}): "
        f"p50={_percentile(api_latencies_ms, 50):.3f}, "
        f"p95={_percentile(api_latencies_ms, 95):.3f}, "
        f"p99={_percentile(api_latencies_ms, 99):.3f}"
    )
    print(format_evaluation_report(evaluate_predictions(generated, verdicts)))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run all-7-rule compliance benchmark.")
    parser.add_argument("--num-calls", type=int, default=3000)
    parser.add_argument("--api-calls", type=int, default=100)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    return run_benchmark(
        num_calls=args.num_calls,
        api_calls=args.api_calls,
        workers=args.workers,
        seed=args.seed,
    )


if __name__ == "__main__":
    raise SystemExit(main())
