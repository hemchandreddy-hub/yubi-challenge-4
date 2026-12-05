"""Invariant tests I4-I8 (order/worker independence, evidence, uncertainty, monotonicity, crash safety)."""

from __future__ import annotations

import asyncio
import os
import signal
import sqlite3
import time
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from src.datagen.generator import SyntheticCallGenerator
from src.jobqueue.memory_queue import InMemoryCallQueue
from src.jobqueue.worker_pool import AuditWorkerPool, evaluate_call_worker
from src.models.call import CallTranscript, Segment, Speaker
from src.models.ruleset import load_ruleset
from src.models.verdict import VerdictStatus
from src.rules.engine import RuleEngine
from src.storage.sqlite_store import SQLiteAuditStore

RULESET_PATH = Path(__file__).resolve().parents[2] / "src" / "rules" / "ruleset_v1.json"

_SAMPLE_TEXTS = st.sampled_from(
    [
        "Hello, this call is being recorded for quality purposes.",
        "Your monthly EMI of Rs 4850 is due today.",
        "Please verify your date of birth 14 May 1994.",
        "Your full account number is 482910349921.",
        "Stop making excuses, you shameless defaulter.",
        "Pay today and I guarantee a 50 percent discount and waiver.",
        "Please stop calling me right now.",
        "Understood, ending the call now. Goodbye.",
        "Yes, I am listening.",
    ]
)


def _segment_strategy() -> st.SearchStrategy[Segment]:
    return st.builds(
        Segment,
        speaker=st.sampled_from(list(Speaker)),
        lang=st.sampled_from(["en", "hi", "ta", "hinglish", "tanglish", "fr", "unknown"]),
        text=_SAMPLE_TEXTS,
        asr_confidence=st.one_of(
            st.none(),
            st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
        ),
        start_ms=st.integers(min_value=0, max_value=10000),
        end_ms=st.integers(min_value=10000, max_value=20000),
    )


def _call_strategy() -> st.SearchStrategy[CallTranscript]:
    return st.builds(
        CallTranscript,
        call_id=st.text(
            alphabet="abcdefghijklmnopqrstuvwxyz0123456789-",
            min_size=3,
            max_size=12,
        ),
        segments=st.lists(_segment_strategy(), min_size=0, max_size=12).map(tuple),
    )


def _gated_once_worker(
    call_json: str, ruleset_json: str, disabled_rules: tuple[str, ...] = ()
) -> str:
    """Pause in-flight calls behind release.flag so ~20 calls are active at SIGKILL."""
    marker_dir = Path(os.environ["YUBI_INVARIANT_KILL_DIR"])
    pid_file = marker_dir / "worker.pid"
    release_file = marker_dir / "release.flag"
    if not release_file.exists():
        try:
            with pid_file.open("x", encoding="utf-8") as handle:
                handle.write(str(os.getpid()))
        except FileExistsError:
            pass
        deadline = time.monotonic() + 5.0
        while not release_file.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
    return evaluate_call_worker(call_json, ruleset_json, disabled_rules)


async def _run_batch(
    calls: list[CallTranscript],
    db_path: Path,
    num_workers: int,
) -> dict[str, object]:
    ruleset = load_ruleset(RULESET_PATH)
    store = SQLiteAuditStore(db_path)
    queue = InMemoryCallQueue()
    pool = AuditWorkerPool(
        queue=queue,
        store=store,
        ruleset=ruleset,
        num_workers=num_workers,
    )
    await pool.start()
    try:
        for call in calls:
            _, inserted = store.ingest_call(call)
            if inserted:
                await queue.enqueue(call.call_id)
        await pool.drain(timeout=20.0)
        counts = store.counts()
        assert counts["dead_letters"] == 0, f"Unexpected dead letters: {counts}"
        return {call.call_id: store.get_verdict(call.call_id) for call in calls}
    finally:
        await pool.stop()
        store.close()


@settings(max_examples=25, deadline=None)
@given(perm=st.permutations(range(8)))
def test_i4_order_independence(perm: list[int]) -> None:
    """I4 (order): Evaluating calls in any permutation yields identical verdicts."""
    engine = RuleEngine(load_ruleset(RULESET_PATH))
    gen = SyntheticCallGenerator(seed=101)
    scenarios = ["compliant", "R1", "R2", "R3_split", "R4", "R5", "R6", "R7"]
    base_calls = [
        gen.generate_call(f"i4-{i}", scenario=sc, lang="en").call
        for i, sc in enumerate(scenarios)
    ]

    forward = {c.call_id: engine.evaluate(c) for c in base_calls}
    permuted = {base_calls[i].call_id: engine.evaluate(base_calls[i]) for i in perm}
    assert forward == permuted


def test_i4_worker_count_independence(tmp_path: Path) -> None:
    """I4 (worker count): 1 worker vs 3 workers produce identical verdicts."""
    gen = SyntheticCallGenerator(seed=101)
    scenarios = ["compliant", "R1", "R2", "R3_split", "R4", "R5", "R6", "R7"]
    calls = [
        gen.generate_call(f"i4w-{i}", scenario=sc, lang="en").call
        for i, sc in enumerate(scenarios)
    ]
    res_1w = asyncio.run(_run_batch(calls, tmp_path / "w1.db", num_workers=1))
    res_3w = asyncio.run(
        _run_batch(list(reversed(calls)), tmp_path / "w3.db", num_workers=3)
    )
    assert res_1w == res_3w
    assert all(v is not None for v in res_1w.values())


@settings(max_examples=25, deadline=None)
@given(call=_call_strategy())
def test_i5_evidence_points_to_real_segments(call: CallTranscript) -> None:
    """I5: Every violation and uncertainty index points to real segments in that call."""
    engine = RuleEngine(load_ruleset(RULESET_PATH))
    verdict = engine.evaluate(call)
    n = len(call.segments)
    for violation in verdict.violations:
        assert len(violation.evidence_indices) >= 1
        for idx in violation.evidence_indices:
            assert 0 <= idx < n
    for idx in verdict.uncertain_indices:
        assert 0 <= idx < n


@settings(max_examples=25, deadline=None)
@given(
    low_conf=st.one_of(
        st.none(),
        st.floats(min_value=0.0, max_value=0.749, allow_nan=False, allow_infinity=False),
    ),
    lang=st.sampled_from(["en", "hi", "ta", "hinglish", "tanglish"]),
)
def test_i6_uncertainty_safety_never_compliant_on_low_confidence(
    low_conf: float | None, lang: str
) -> None:
    """I6: Never COMPLIANT when a rule-critical disclosure segment is below threshold."""
    engine = RuleEngine(load_ruleset(RULESET_PATH))
    call = CallTranscript(
        call_id="i6-check",
        segments=(
            Segment(
                speaker=Speaker.BORROWER,
                lang=lang,
                text="Yes go ahead.",
                asr_confidence=0.95,
                start_ms=0,
                end_ms=900,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang=lang,
                text="This call is recorded for quality.",
                asr_confidence=low_conf,
                start_ms=1000,
                end_ms=2200,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang=lang,
                text="Your EMI installment is due today.",
                asr_confidence=0.95,
                start_ms=2400,
                end_ms=3600,
            ),
        ),
    )
    verdict = engine.evaluate(call)
    assert verdict.verdict != VerdictStatus.COMPLIANT
    assert 1 in verdict.uncertain_indices


@settings(max_examples=25, deadline=None)
@given(
    base_scenario=st.sampled_from(
        ["compliant", "R1", "R2", "R3_single", "R4", "R5", "R6", "R7"]
    ),
    viol_kind=st.sampled_from(["R3", "R5", "R6"]),
    lang=st.sampled_from(["en", "hi", "ta"]),
)
def test_i7_monotonicity_appending_violating_segment(
    base_scenario: str, viol_kind: str, lang: str
) -> None:
    """I7: Appending a violating segment never turns VIOLATION into COMPLIANT."""
    engine = RuleEngine(load_ruleset(RULESET_PATH))
    base_call = (
        SyntheticCallGenerator(seed=42)
        .generate_call("i7-base", scenario=base_scenario, lang=lang)  # type: ignore[arg-type]
        .call
    )
    v_before = engine.evaluate(base_call)

    suffix_text = {
        "R3": "Your full account number is 482910349921.",
        "R5": "We will send recovery agents to humiliate you, defaulter.",
        "R6": "Pay today and I guarantee a 50 percent discount and full waiver.",
    }[viol_kind]
    last_end = base_call.segments[-1].end_ms if base_call.segments else 0
    appended = Segment(
        speaker=Speaker.AGENT,
        lang="en",
        text=suffix_text,
        asr_confidence=0.95,
        start_ms=last_end + 100,
        end_ms=last_end + 1500,
    )
    extended_call = base_call.model_copy(
        update={"segments": (*base_call.segments, appended)}
    )
    v_after = engine.evaluate(extended_call)

    assert v_after.verdict == VerdictStatus.VIOLATION
    if v_before.verdict == VerdictStatus.VIOLATION:
        assert v_after.verdict == VerdictStatus.VIOLATION
        before_rules = {v.rule_id for v in v_before.violations}
        after_rules = {v.rule_id for v in v_after.violations}
        assert before_rules.issubset(after_rules)


def test_i8_crash_safety_worker_kill_loses_and_duplicates_nothing(
    tmp_path: Path, monkeypatch
) -> None:
    """I8: Kill a worker while 20 calls are in flight; assert 20 verdicts, 0 DLQ, 1 row/call."""
    monkeypatch.setenv("YUBI_INVARIANT_KILL_DIR", str(tmp_path))
    ruleset = load_ruleset(RULESET_PATH)
    engine = RuleEngine(ruleset)
    gen = SyntheticCallGenerator(seed=77)
    scenarios = ("compliant", "R1", "R2", "R3_single", "R4", "R5", "R6", "R7")
    calls = [
        gen.generate_call(f"i8-{i:02d}", scenario=scenarios[i % len(scenarios)], lang="en").call
        for i in range(20)
    ]

    db_path = tmp_path / "i8.db"
    store = SQLiteAuditStore(db_path)
    queue = InMemoryCallQueue()
    for call in calls:
        store.ingest_call(call)

    async def scenario() -> None:
        pool = AuditWorkerPool(
            queue=queue,
            store=store,
            ruleset=ruleset,
            num_workers=3,
            worker_fn=_gated_once_worker,
        )
        await pool.start()
        try:
            pid_file = tmp_path / "worker.pid"
            release_file = tmp_path / "release.flag"
            deadline = asyncio.get_running_loop().time() + 10.0
            while not pid_file.exists():
                if asyncio.get_running_loop().time() > deadline:
                    raise TimeoutError("Worker never wrote worker.pid")
                await asyncio.sleep(0.02)

            victim_pid = int(pid_file.read_text(encoding="utf-8"))
            # All 20 calls are in flight (workers blocked on release.flag); kill one worker.
            os.kill(victim_pid, signal.SIGKILL)
            release_file.write_text("go", encoding="utf-8")
            await pool.drain(timeout=20.0)
        finally:
            await pool.stop()

    try:
        asyncio.run(scenario())
        assert store.counts() == {
            "calls": 20,
            "verdicts": 20,
            "dead_letters": 0,
            "pending": 0,
        }
        conn = sqlite3.connect(str(db_path))
        try:
            rows = conn.execute(
                "SELECT call_id, COUNT(*) FROM verdicts GROUP BY call_id"
            ).fetchall()
        finally:
            conn.close()
        assert len(rows) == 20
        assert all(count == 1 for _, count in rows)
        for call in calls:
            assert store.get_verdict(call.call_id) == engine.evaluate(call)
    finally:
        store.close()
