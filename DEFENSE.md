# Live Defense Cheat Sheet (`DEFENSE.md`)

A one-page reference for defending every implemented module (what it does, why it is designed this way, and what its real weaknesses are).

---

## 1. Data Contracts (`src/models/`)

- **`call.py` (`Speaker`, `Segment`, `CallTranscript`):**
  - *What:* Frozen Pydantic v2 models for input calls (`speaker`, normalized `lang`, `text`, optional `asr_confidence`, `start_ms`/`end_ms`).
  - *Why:* `frozen=True` + `tuple[Segment, ...]` prevent rules from mutating shared call data; accepting `asr_confidence=None` and arbitrary `lang` strings lets noisy/unsupported calls reach `NEEDS_REVIEW` instead of failing ingestion.
  - *Weakness:* Checks `end_ms >= start_ms` per segment, not cross-segment timestamp ordering (`segments[i+1].start_ms < segments[i].start_ms`), so out-of-order ASR segments are trusted as ordered.

- **`verdict.py` (`VerdictStatus`, `Severity`, `Violation`, `AuditVerdict`, `DeadLetterRecord`):**
  - *What:* Immutable output models enforcing runtime boundary checks: sorted/unique non-negative `evidence_indices`, `COMPLIANT` cannot carry violations or `uncertain_indices`, `VIOLATION` requires `violations`, and `NEEDS_REVIEW` requires `uncertain_indices` or `review_reason` with zero `violations`.
  - *Why:* Makes precedence (`VIOLATION > NEEDS_REVIEW > COMPLIANT`) and I6/I5 violations fail loudly at runtime if a rule engine bug tries to emit an inconsistent verdict.
  - *Weakness:* `AuditVerdict` does not know `len(segments)`, so upper-bound evidence validation (`idx < len(segments)`) must still run inside `RuleEngine`.

- **`ruleset.py` (`RulesetConfig`, `RuleSetting`, `load_ruleset`):**
  - *What:* Loads versioned JSON config (`ruleset_version`, `asr_confidence_threshold`, digit bounds, `language_families`, rule flags/severities, `concepts`), normalizing tags like `en-IN` $\to$ `en`.
  - *Why:* Decouples policy tuning and version tracking from Python code; sharing `language_families` prevents generator/R2 mismatches.
  - *Weakness:* `languages_compatible()` uses set intersection, so `hinglish` (`{hi, en}`) and `tanglish` (`{ta, en}`) count as compatible via `en` — a policy choice you should state explicitly.

---

## 2. Synthetic Data (`src/datagen/`)

- **`phrases.py` (`PHRASE_BANK`):**
  - *What:* Multilingual loan-collection utterance templates (`en`, `hi`, `ta`, `hinglish`, `tanglish`) partitioned into `train` and `holdout` splits.
  - *Why:* Deterministic, offline, and separates unseen holdout phrasing from baseline development templates.
  - *Weakness:* Same-author synthetic templates have bounded phrasing diversity compared to real call-center ASR; non-English templates should be reviewed by native speakers.

- **`generator.py` (`SyntheticCallGenerator`, `GeneratedCall`):**
  - *What:* Seeded generator (`random.Random(seed)`) building 17 scenarios (compliant flows, speaker changes, language switches, R1–R7, low/missing confidence, precedence, multi-violation) using `block = idx // len(ALL_SCENARIOS)` so split, language, and scenario stay unconfounded.
  - *Why:* Produces unambiguous ground truth for per-rule and per-language precision/recall without touching real PII.
  - *Weakness:* Advancing RNG state means reproducibility holds across fresh `SyntheticCallGenerator(seed=...)` instances, not repeated calls on one instance; scenarios isolate violations cleanly rather than arbitrary noisy interleaving.

---

## 3. Rules & Rule Engine (`src/rules/`)

- **`ruleset_v1.json` & `translator.py` (`OfflineKeywordTranslator`):**
  - *What:* General domain cue lexicon + offline NFKC normalizer and bilingual word/stem gloss stand-in (zero online API calls).
  - *Why:* Deterministic, offline, and strictly isolated from `holdout` templates (verified by `test_lexicon_leakage.py`).
  - *Weakness:* Keyword/stem matching misses unseen idioms and slang (`883/1003 = 88.0%` exact match on holdout across all 7 rules `R1`–`R7` in `tests/perf/benchmark.py` with `seed=42`: `R5` recall `0.390`, `R7` recall `0.797`, missing e.g. `"deadbeat"`, `"cease contacting"`, `"zaleel"`, `"scene poduvom"`), which real MT or NLU would catch.

- **`base.py` (`BaseRule`, `RuleEvaluation`, `contains_cue`, `matches_concept`):**
  - *What:* Shared rule interface and boundary-aware cue matcher (ASCII regex non-alphanumeric boundaries; UTF-8 substring match for Devanagari/Tamil).
  - *Why:* ASCII boundaries stop `"emi"` matching `"reminder"` or `"due"` matching `"reduce"`, while UTF-8 substrings preserve Tamil/Hindi inflections.
  - *Weakness:* Substring matching on short Indic stems can over-match rare unrelated words if careless cues are added to config.

- **`r1_disclosure_order.py` (`R1`) & `r4_third_party_leak.py` (`R4`):** *(Written by Antigravity at candidate's request; see `AI_LOG.md` Entry 8.)*
  - *What:* Single-pass stateful checks tracking confident earlier disclosure before `payment_discussion` (`R1`), and `THIRD_PARTY`/`UNKNOWN` speaker changes cleared only by agent `identity_verification` prompt + confident `BORROWER` turn before `loan_details` (`R4`).
  - *Why:* Mirrors `R2`'s single-pass structure and propagates low-confidence critical turns to `uncertain_indices` instead of emitting false violations.
  - *Weakness:* `R4` treats any confident `BORROWER` turn after an `identity_verification` prompt as confirmation without verifying DOB/OTP accuracy. (Standalone `R1` same-segment low-confidence disclosure+payment `I6` bug fixed and covered alongside unprompted-borrower `R4` and mutation regressions; see `AI_LOG.md` Entry 9.)

- **`r2_disclosure_language.py` (`R2`):**
  - *What:* At every agent `payment_discussion` turn, verifies the latest earlier disclosure matches the borrower's latest turn language (`NEEDS_REVIEW` if no borrower turn yet or critical turn is low/missing confidence).
  - *Why:* Anchoring at payment turns handles mid-call language switches (`R2_switch`) cleanly while remaining independent of R1.
  - *Weakness:* Relies on upstream ASR `lang` tags being accurate per turn; if ASR mislabels a code-switched turn, R2 follows the tag.

- **`r3_account_number.py` (`R3`):**
  - *What:* Detects 10–18 digit account/ID numbers in a single segment or split across same-speaker segments within `account_split_window_segments` with `account_context`, filtering currency/pincode/date prefixes (`\b` boundary).
  - *Why:* Prevents benign amounts (`Rs 4850` + `₹38800` + `pincode 560001`) from joining into false violations.
  - *Weakness:* Number words (`"four eight two nine"`) are not parsed yet, and a 10-digit mobile number without currency prefix can trigger `R3`.

- **`r5_abuse.py`, `r6_promises.py`, `r7_stop_after_optout.py` (`R5`–`R7`):**
  - *What:* Scan `agent`/`unknown` turns for abuse/threats (`R5`), waivers/discounts (`R6`), and >1 or substantive post-opt-out agent turns (`R7`); low-confidence matches route to `uncertain_indices`.
  - *Why:* Simple linear scans make rules independent, deterministic, and easy to maintain.
  - *Weakness:* `R5`/`R6` recall is bounded by offline lexicon coverage; `R7` relies on detecting `closing_ack` vs payment cues so unusual non-payment follow-ups count as continuation.

- **`engine.py` (`RuleEngine`):**
  - *What:* Runs enabled rules sorted by `rule_id`, enforces I5 bounds (`0 <= idx < len(segments)`), flags empty or unsupported-language calls for review, and resolves `VIOLATION > NEEDS_REVIEW > COMPLIANT`.
  - *Why:* Guarantees determinism (I3), segment-append monotonicity (I7), and strict I6 uncertainty safety in one central choke point.
  - *Weakness:* Runs rules sequentially per call inside a worker (Phase 3 multiprocessing handles cross-call parallelism).

---

## 4. Phase 3 Pipeline (`src/jobqueue/`, `src/storage/`, `src/api/`, `src/cli.py`)
- `CallQueue` ABC (`InMemoryCallQueue` default over `asyncio.Queue`) $\to$ `AuditWorkerPool` (`ProcessPoolExecutor` with `spawn` context + `evaluate_call_worker`) $\to$ single-writer `SQLiteAuditStore` (WAL mode: `calls`, `verdicts`, `dead_letters`, `INSERT OR IGNORE` idempotency, `BrokenProcessPool` pool replacement + re-enqueue) $\to$ FastAPI (`POST /calls`, `GET /verdicts/{call_id}`, `GET /health`) and `src/cli.py`.
- Verified Docker `make run` baseline (Python 3.11.18, Linux `x86_64` container, 12 CPUs, 7.6 GiB RAM, 2 workers, synthetic data `seed=42`): cold `docker build` (`python:3.11.18-slim`) took `34.5s`; cached `make run` took `22.9s` total (cold total is roughly one minute, well under 3 minutes). Results: `50 passed in 10.41s`; CLI (300 calls) `476.4 calls/s` (`0.63s`), rule-engine `p50=0.445`, `p95=0.802`, `p99=1.400` ms; benchmark (3000 calls + 100 API) batch `1059.2 calls/s` (`2.83s`), rule-engine `p50=0.442`, `p95=0.792`, `p99=1.028` ms, API end-to-end `p50=10.609`, `p95=11.630`, `p99=12.145` ms. Throughput varies between runs and environments (batch `940.0-1059.2 calls/s` across four runs; the WSL run on a Windows-mounted drive was slower, `110.5 calls/s` on the CLI), while precision, recall, and accuracy are deterministic and identical in WSL and Docker.

---

## 5. Short Live Q&A Answers (First-Person)

1. **Why Python for a Java role?**
   The problem asked for Python 3.11, and this problem is mostly text rules, Pydantic validation, FastAPI, and Hypothesis property tests. Still, I kept the boundaries clean—`CallQueue`, `Translator`, and `BaseRule`—so the exact same architecture maps directly to Java (`BlockingQueue`/Kafka, Jackson, JDBC).
2. **Why keyword rules?**
   I needed something deterministic, offline, and easy to point back to exact segment indices for `I3` and `I5`, with zero external API calls. Because translation sits behind `Translator`, I can swap in neural MT or a classifier later without touching the rules.
3. **What breaks at 10x?**
   Right now the rule engine scales linearly with segment count (`O(N)` per rule; `R3`'s split-chunk loop in `src/rules/r3_account_number.py` is bounded by a 3-segment window and max 18 digits). At 10x (~1M calls/day), the single SQLite writer, the in-process `asyncio.Queue`, and single-machine CPU cores are what I expect to bottleneck first. I would swap `InMemoryCallQueue` for Redis Streams or Kafka keyed by `call_id`, move SQLite to PostgreSQL (`ON CONFLICT DO NOTHING`), and scale stateless workers.
4. **Why a single SQLite writer?**
   If multiple worker processes write to SQLite concurrently, they hit `"database is locked"` errors. Instead, my worker processes are pure functions (`JSON -> JSON`), and only the single coordinator event loop writes to SQLite WAL inside atomic transactions.
5. **What does holdout really measure?**
   Honestly, it mostly checks whether my rules survive rephrased sentences that still share core domain stems like `recorded`, `emi`, or `waive`. When holdout actually changed to unseen slang like `"deadbeat"` or `"scene poduvom"`, `R5` holdout recall dropped to `0.390` (`69/177` in the 3,000-call `seed=42` benchmark; `6/18 = 0.333` in the 300-call CLI run).
6. **What happens when a worker is killed?**
   `ProcessPoolExecutor` raises `BrokenProcessPool`, failing the in-flight future. My coordinator catches it, replaces the broken pool under an async lock, resets the interrupted call to `PENDING` without burning its retry count, and re-enqueues it so SQLite `INSERT OR IGNORE` commits exactly one verdict (`I8`).
7. **How would I add rule R8 live?**
   I would add `"R8"` severity and cues to `ruleset_v1.json` (bumping `ruleset_version`), write a small `BaseRule` subclass in `src/rules/`, register it in `default_rules()` inside `src/rules/engine.py`, and add synthetic scenarios plus tests.
