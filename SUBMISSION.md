# Problem 4: AI Voice Agent Safety & Invariant Verification — Multilingual Voice-Agent Compliance Auditor

- **Full Name:** [Candidate Full Name]
- **College Name | Roll Number:** [College Name | Roll Number]
- **GitHub Repo URL:** [GitHub Repo URL]
- **Target Commit Hash:** [Target Commit Hash]

## 1. Problem Definition
Autonomous loan-collection voice agents placing ~100,000 daily calls risk regulatory violations across code-switched languages (English, Hindi, Tamil, Hinglish, Tanglish), speaker transitions (`agent`, `borrower`, `third_party`, `unknown`), and noisy ASR transcripts. The system must continuously audit transcripts and emit deterministic verdicts (`COMPLIANT`, `VIOLATION`, or `NEEDS_REVIEW`) with evidence while never dropping or duplicating calls.

## 2. Solution Approach
From a user's view: (1) submit a call transcript via REST or batch CLI; (2) persist it idempotently by `call_id`; (3) run versioned policy rules (`R1`–`R7`) in worker processes; and (4) fetch the verdict or dead-letter record with evidence indices.
Key trade-offs: versioned JSON config (`ruleset_v1.json`) avoids YAML boolean coercion (`"no"`/`"on"`); an offline stem translator trades idiom recall for zero network calls and determinism; and single-writer SQLite WAL trades multi-node write scaling for simple crash recovery.

## 3. User Interface
FastAPI provides `POST /calls` (idempotent `202`), `GET /verdicts/{call_id}` (`200` verdict, `202` pending, `422` dead-lettered, `404` unknown), and `GET /health` (queue depth and counts). A CLI runner (`python -m src.cli`) and benchmark script (`tests/perf/benchmark.py`) run via `make run`.

## 4. System Architecture and Technical Approach
Frozen Pydantic v2 models (`CallTranscript`, `AuditVerdict`, `RulesetConfig`) keep calls immutable across rules. `CallQueue` (`asyncio.Queue` default) dispatches `call_id`s to `AuditWorkerPool` (`ProcessPoolExecutor`, `spawn` context), where stateless workers call `RuleEngine`.
`OfflineKeywordTranslator` applies Unicode `NFKC` normalization and bilingual stem glosses; ASCII cues use non-alphanumeric boundaries while Devanagari/Tamil cues match UTF-8 stems. `R1` and `R2` evaluate independently at payment segments; `R3` checks 10–18 digit runs across single and split segments while filtering word-bounded currency/pincode/date prefixes. Precedence is strictly `VIOLATION > NEEDS_REVIEW > COMPLIANT`.

## 5. Invariants, Concurrency, and Edge Conditions
SQLite WAL (`calls`, `verdicts`, `dead_letters`) uses `PRIMARY KEY (call_id)` and `INSERT OR IGNORE` (`I2`). Only the single coordinator event loop writes to SQLite, preventing lock contention. Calls persist before queuing (`I1`), unfinished calls recover on startup, and `BrokenProcessPool` (worker `SIGKILL`) replaces the pool and re-queues in-flight calls without drops or duplicates (`I8`); repeated rule errors dead-letter after 3 attempts.
Property/unit tests verify evidence bounds (`I5`), low/missing-confidence safety (`I6`), append monotonicity (`I7`), order/worker independence (`I4`), empty/1-segment/`unknown`-speaker/unsupported-language/duplicate-ID edge cases, and 5,000-segment calls (`I1`–`I3`, `R1`, `R4` pending final author completion).

## 6. Empirical Benchmarks
- **Environment:** [TBD: Docker/host CPU, RAM, OS, Python 3.11.x]
- **Dataset:** Synthetic seeded calls (`seed=42`, mixed `train`/`holdout`, `[TBD]` calls)
- **Throughput & Latency:** Throughput `[TBD]` calls/s; CPU latency `p50=[TBD]ms`, `p95=[TBD]ms`, `p99=[TBD]ms`; API end-to-end `p50=[TBD]ms`, `p95=[TBD]ms`, `p99=[TBD]ms`
- **Train / Holdout Precision & Recall:** `[TBD: paste per-rule R1-R7 and per-language P/R table]`

## 7. Trade-offs and Scalability Limits
All data is synthetic; the lexicon and synthetic templates were authored in the same session, and `hi`/`ta`/`R6` holdout phrases reuse core domain keywords. Holdout measures robustness to rephrasing (`R5` recall is low on novel idioms), residual stem-level leakage remains possible, and `OfflineKeywordTranslator` is a stand-in for real MT—missed threat phrasing causes a call to return `COMPLIANT`.
At 10x load (~1M calls/day), single-writer SQLite and in-process `asyncio.Queue` saturate first. Swapping `InMemoryCallQueue` for Redis Streams or Kafka (`call_id`-partitioned), swapping SQLite for PostgreSQL (`ON CONFLICT DO NOTHING`), scaling stateless workers, and replacing keyword lookup with neural MT/classifiers removes these limits.

## 8. AI Assistance Audit Log
Tools used: **Antigravity** (pair programmer) and **Claude** (second reviewer). Real issues recorded in `AI_LOG.md`:
1. **Split/scenario confound (`generator.py`):** `idx % 12` vs `idx % 3` locked scenarios to fixed splits; caught by user + Claude; fixed via `block = idx // 17`.
2. **Wrong `R2` labels (`generator.py`):** Labeled `en` disclosure for `hinglish`/`tanglish` as `VIOLATION`; caught by user + Claude; fixed via `language_families`.
3. **Missing `\b` in `R3` filter (`r3_account_number.py`):** `"numbers "` matched `"rs"`, dropping a split chunk; caught by test failure; fixed with leading `\b`.
4. **Holdout leakage (`ruleset_v1.json`, `translator.py`):** User + Claude audit found 4 three-word overlaps and 6 holdout cues; removed and guarded via `test_lexicon_leakage.py`.
