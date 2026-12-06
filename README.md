# Multilingual Voice-Agent Compliance Auditor

Audits loan-collection call transcripts (`en`, `hi`, `ta`, `hinglish`, `tanglish`) against configurable policy rules (`R1`–`R7`) with exact segment evidence, ASR confidence gating (`NEEDS_REVIEW`), idempotent single-writer SQLite persistence, and crash-safe multiprocessing workers.

> **Verification & authorship notice:** Docker build and `make run` are verified (`python:3.11.18-slim` cold `docker build` took `34.5s`; cached `make run` took `22.9s` total; cold total is roughly one minute, well under 3 minutes). Rules `R1`, `R4`, and invariant tests `I1`–`I3` were written by Antigravity at the candidate's explicit request (`AI_LOG.md` Entry 8).

---

## Run Command

```bash
make run
```

`make run` executes, in order:
1. `docker build -t yubi-auditor:1.0.0 .` (`python:3.11.18-slim`, pinned `requirements.txt`)
2. `docker run --rm yubi-auditor:1.0.0 pytest -v` (unit, leakage, invariant, and adversarial suites)
3. `docker run --rm yubi-auditor:1.0.0 python -m src.cli --num-calls 300 --workers 2` (sample synthetic generation + parallel audit)
4. `docker run --rm yubi-auditor:1.0.0 python -m tests.perf.benchmark --num-calls 3000 --api-calls 100 --workers 2` (throughput, latency, and split P/R benchmark)

Heavy stress benchmarking (`20,000` calls) is isolated behind `make bench-large`. To verify a fresh clone under the 3-minute rule: `bash scripts/fresh_clone_check.sh .` (or pass `local` as the second arg).

- **Official Docker `make run` baseline (Python 3.11.18, Linux `x86_64` container, 12 CPUs, 7.6 GiB RAM, 2 workers, synthetic data `seed=42`):** Cold `docker build` (`python:3.11.18-slim`) took `34.5s`; cached `make run` took `22.9s` total (cold total is roughly one minute, well under 3 minutes). Results: tests `50 passed in 10.41s`; CLI (300 calls) `476.4 calls/s` (`0.63s`), rule-engine `p50=0.445`, `p95=0.802`, `p99=1.400` ms; benchmark (3000 calls + 100 API) batch `1059.2 calls/s` (`2.83s`), rule-engine `p50=0.442`, `p95=0.792`, `p99=1.028` ms, API end-to-end `p50=10.609`, `p95=11.630`, `p99=12.145` ms (`1997/1997 = 100%` train, `883/1003 = 88.0%` holdout exact). Throughput varies between runs and environments (batch `940.0-1059.2 calls/s` across four runs; the WSL run on a Windows-mounted drive was slower, `110.5 calls/s` on the CLI), while precision, recall, and accuracy are deterministic and identical in WSL and Docker.

---

## Architecture Flow

```text
FastAPI (POST /calls, GET /verdicts/{call_id}, GET /health)
  │  1. Persist raw call idempotently (SQLite WAL: INSERT OR IGNORE)
  ▼
CallQueue ABC (default: InMemoryCallQueue over asyncio.Queue)
  │  2. Pass call_id references to coordinator loop
  ▼
AuditWorkerPool (ProcessPoolExecutor, spawn context)
  │  3. Stateless pure evaluation (call_json + ruleset_json -> verdict_json)
  │     On BrokenProcessPool (worker kill): replace pool + re-enqueue unfinished calls
  ▼
RuleEngine (deterministic sorted R1..R7 + OfflineKeywordTranslator + I5/I6/I7 checks)
  │  4. Single coordinator writer commits verdict or dead-letter atomically
  ▼
SQLiteAuditStore (WAL mode: calls, verdicts, dead_letters)
```

---

## Rule Definitions (`R1`–`R7`, Configured via `src/rules/ruleset_v1.json`)

- **R1 & R2 (independent):** At every agent `payment_discussion` segment:
  - **R1** requires an earlier confident agent disclosure segment.
  - **R2** requires the most recent earlier disclosure to be language-compatible with the borrower's most recent segment (`hinglish` = `{hi, en}`, `tanglish` = `{ta, en}`, normalized tags like `en-IN` $\to$ `en`); if no borrower segment exists yet (or critical confidence is low/missing), route to `NEEDS_REVIEW`.
- **R3:** No full 10–18 digit account/ID number spoken in one segment or split across nearby same-speaker segments with account context (word-bounded currency/pincode/date filters prevent false joins).
- **R4:** No loan details after `third_party`/`unknown` speaker change until agent requests identity verification and `borrower` confirms.
- **R5:** No threats or abusive language across supported languages.
- **R6:** No unauthorized promises (waivers, rebates, discounts).
- **R7:** Call must not continue beyond at most one pure closing acknowledgment after borrower asks to stop.

---

## Translation Stand-In & Distributed Queue Swap (Redis / Kafka)

- **Translation (`src/rules/translator.py`):** `OfflineKeywordTranslator` implements `Translator` locally using Unicode `NFKC` normalization and a small bilingual stem glossary as an **explicit offline stand-in** for real machine translation (zero online API calls).
- **Swapping `InMemoryCallQueue` for Redis Streams or Kafka:** All queue callers depend only on `CallQueue` (`enqueue`, `dequeue`, `task_done`, `qsize`). At >1 API replica or >10x scale (~1M calls/day), replace `InMemoryCallQueue` with a Redis Streams (`XADD`/`XREADGROUP`/`XACK`) or Kafka (`call_id` partitioned by key) adapter and swap `SQLiteAuditStore` for PostgreSQL with `ON CONFLICT (call_id) DO NOTHING`, keeping stateless worker evaluation unchanged.
