# Multilingual Voice-Agent Compliance Auditor

Audits loan-collection call transcripts (`en`, `hi`, `ta`, `hinglish`, `tanglish`) against configurable policy rules (`R1`–`R7`) with exact segment evidence, ASR confidence gating (`NEEDS_REVIEW`), idempotent single-writer SQLite persistence, and crash-safe multiprocessing workers.

> **Verification status notice:** Docker Desktop was not running during development, so the `Dockerfile` build (`python:3.11.18-slim`) and container run are **unverified** until you run `make run` with Docker Desktop active. Do not assume Docker works until `docker build` passes locally. Current repository state leaves `R1`, `R4`, and `I1`–`I3` as author-implemented stubs (`NotImplementedError`), so full end-to-end runs (`make run`, `tests/invariants/`, `tests/adversarial/`, `tests/perf/benchmark.py`) fail on those stubs until you implement them.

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
  - **R1** *(author-implemented)* requires an earlier agent disclosure segment.
  - **R2** requires the most recent earlier disclosure to be language-compatible with the borrower's most recent segment (`hinglish` = `{hi, en}`, `tanglish` = `{ta, en}`, normalized tags like `en-IN` $\to$ `en`); if no borrower segment exists yet (or critical confidence is low/missing), route to `NEEDS_REVIEW`.
- **R3:** No full 10–18 digit account/ID number spoken in one segment or split across nearby same-speaker segments with account context (word-bounded currency/pincode/date filters prevent false joins).
- **R4** *(author-implemented)*: No loan details after `third_party`/`unknown` speaker change until agent requests identity verification and `borrower` confirms.
- **R5:** No threats or abusive language across supported languages.
- **R6:** No unauthorized promises (waivers, rebates, discounts).
- **R7:** Call must not continue beyond at most one pure closing acknowledgment after borrower asks to stop.

---

## Translation Stand-In & Distributed Queue Swap (Redis / Kafka)

- **Translation (`src/rules/translator.py`):** `OfflineKeywordTranslator` implements `Translator` locally using Unicode `NFKC` normalization and a small bilingual stem glossary as an **explicit offline stand-in** for real machine translation (zero online API calls).
- **Swapping `InMemoryCallQueue` for Redis Streams or Kafka:** All queue callers depend only on `CallQueue` (`enqueue`, `dequeue`, `task_done`, `qsize`). At >1 API replica or >10x scale (~1M calls/day), replace `InMemoryCallQueue` with a Redis Streams (`XADD`/`XREADGROUP`/`XACK`) or Kafka (`call_id` partitioned by key) adapter and swap `SQLiteAuditStore` for PostgreSQL with `ON CONFLICT (call_id) DO NOTHING`, keeping stateless worker evaluation unchanged.
