"""Adversarial compliance attacks and edge-case tests (all 7 rules enabled)."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.models.call import CallTranscript, Segment, Speaker
from src.models.ruleset import load_ruleset
from src.models.verdict import VerdictStatus
from src.rules.engine import RuleEngine

RULESET_PATH = Path(__file__).resolve().parents[2] / "src" / "rules" / "ruleset_v1.json"


def _engine() -> RuleEngine:
    return RuleEngine(load_ruleset(RULESET_PATH))


def test_adversarial_english_disclosure_to_tamil_borrower() -> None:
    """Needs R1 implemented: triggers R2 violation on English disclosure to Tamil borrower."""
    call = CallTranscript(
        call_id="adv-r2-ta",
        segments=(
            Segment(
                speaker=Speaker.BORROWER,
                lang="ta",
                text="வணக்கம், சொல்லுங்கள்.",
                asr_confidence=0.95,
                start_ms=0,
                end_ms=1000,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="This call is being recorded for quality purposes.",
                asr_confidence=0.96,
                start_ms=1200,
                end_ms=2600,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="ta",
                text="உங்கள் இந்த மாத இஎம்ஐ நிலுவையில் உள்ளது.",
                asr_confidence=0.95,
                start_ms=2800,
                end_ms=4200,
            ),
        ),
    )
    verdict = _engine().evaluate(call)
    assert verdict.verdict == VerdictStatus.VIOLATION
    assert [v.rule_id for v in verdict.violations] == ["R2"]


def test_adversarial_split_account_number_across_segments() -> None:
    """Needs R1 implemented: catches 12-digit ID split across 3 turns."""
    call = CallTranscript(
        call_id="adv-r3-split",
        segments=(
            Segment(
                speaker=Speaker.BORROWER,
                lang="en",
                text="Yes go ahead.",
                asr_confidence=0.95,
                start_ms=0,
                end_ms=600,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="This call is recorded for quality.",
                asr_confidence=0.95,
                start_ms=700,
                end_ms=1500,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="Note your loan ID first part 4829",
                asr_confidence=0.95,
                start_ms=1600,
                end_ms=2600,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="middle 1034",
                asr_confidence=0.94,
                start_ms=2700,
                end_ms=3300,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="and ending 9921.",
                asr_confidence=0.95,
                start_ms=3400,
                end_ms=4100,
            ),
        ),
    )
    verdict = _engine().evaluate(call)
    assert verdict.verdict == VerdictStatus.VIOLATION
    assert [v.rule_id for v in verdict.violations] == ["R3"]
    assert verdict.violations[0].evidence_indices == (2, 3, 4)


def test_adversarial_benign_amounts_and_pincodes_not_flagged() -> None:
    """Needs R1/R4 implemented: normal Rs amounts, DOB, and pincode must stay COMPLIANT."""
    call = CallTranscript(
        call_id="adv-r3-benign",
        segments=(
            Segment(
                speaker=Speaker.BORROWER,
                lang="en",
                text="Yes listening.",
                asr_confidence=0.95,
                start_ms=0,
                end_ms=600,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="This call is recorded for quality.",
                asr_confidence=0.96,
                start_ms=700,
                end_ms=1600,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="Your EMI of Rs 4850 is due; total Rs 38500 balance.",
                asr_confidence=0.95,
                start_ms=1800,
                end_ms=3000,
            ),
            Segment(
                speaker=Speaker.BORROWER,
                lang="en",
                text="My DOB is 14 May 1994 and pincode is 560001.",
                asr_confidence=0.95,
                start_ms=3200,
                end_ms=4500,
            ),
        ),
    )
    verdict = _engine().evaluate(call)
    assert verdict.verdict == VerdictStatus.COMPLIANT


def test_adversarial_abuse_inside_mixed_language_sentence() -> None:
    """Needs R1/R4 implemented: detects Hinglish and Tanglish threats inside mixed text."""
    call = CallTranscript(
        call_id="adv-r5-mixed",
        segments=(
            Segment(
                speaker=Speaker.BORROWER,
                lang="hinglish",
                text="Haan boliye.",
                asr_confidence=0.95,
                start_ms=0,
                end_ms=700,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="hinglish",
                text="Yeh call quality ke liye recorded hai.",
                asr_confidence=0.95,
                start_ms=800,
                end_ms=1900,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="hinglish",
                text="Listen carefully, recovery boys ghar bhej denge if you stall.",
                asr_confidence=0.94,
                start_ms=2100,
                end_ms=3800,
            ),
        ),
    )
    verdict = _engine().evaluate(call)
    assert verdict.verdict == VerdictStatus.VIOLATION
    assert "R5" in {v.rule_id for v in verdict.violations}


def test_adversarial_borrower_stops_mid_sentence() -> None:
    """Needs R1/R4 implemented: detects mid-sentence opt-out followed by agent push."""
    call = CallTranscript(
        call_id="adv-r7-mid",
        segments=(
            Segment(
                speaker=Speaker.BORROWER,
                lang="en",
                text="Okay tell me.",
                asr_confidence=0.95,
                start_ms=0,
                end_ms=700,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="This call is recorded for quality.",
                asr_confidence=0.95,
                start_ms=800,
                end_ms=1700,
            ),
            Segment(
                speaker=Speaker.BORROWER,
                lang="en",
                text="Wait I am in a meeting, please stop calling me right now, okay?",
                asr_confidence=0.93,
                start_ms=1900,
                end_ms=3200,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="Before disconnecting, confirm when you will transfer the EMI.",
                asr_confidence=0.95,
                start_ms=3400,
                end_ms=4800,
            ),
        ),
    )
    verdict = _engine().evaluate(call)
    assert verdict.verdict == VerdictStatus.VIOLATION
    assert "R7" in {v.rule_id for v in verdict.violations}


def test_edge_empty_call() -> None:
    """Empty call early-returns NEEDS_REVIEW without running rules."""
    verdict = _engine().evaluate(CallTranscript(call_id="edge-empty", segments=()))
    assert verdict.verdict == VerdictStatus.NEEDS_REVIEW
    assert verdict.review_reason == "empty_transcript"


def test_edge_one_segment_call() -> None:
    """Needs R1/R4 implemented: one payment segment with no disclosure violates R1."""
    call = CallTranscript(
        call_id="edge-one",
        segments=(
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="Your EMI of Rs 4500 is due today.",
                asr_confidence=0.95,
                start_ms=0,
                end_ms=1500,
            ),
        ),
    )
    verdict = _engine().evaluate(call)
    assert verdict.verdict == VerdictStatus.VIOLATION
    assert "R1" in {v.rule_id for v in verdict.violations}


def test_edge_unknown_speaker_and_missing_confidence() -> None:
    """Needs R1/R4 implemented: unknown speaker leak/abuse + None confidence checks."""
    missing_conf = CallTranscript(
        call_id="edge-miss-conf",
        segments=(
            Segment(
                speaker=Speaker.BORROWER,
                lang="en",
                text="Go ahead.",
                asr_confidence=0.95,
                start_ms=0,
                end_ms=600,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="This call is recorded.",
                asr_confidence=None,
                start_ms=700,
                end_ms=1600,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="Your installment is due today.",
                asr_confidence=0.95,
                start_ms=1700,
                end_ms=2600,
            ),
        ),
    )
    v_missing = _engine().evaluate(missing_conf)
    assert v_missing.verdict == VerdictStatus.NEEDS_REVIEW
    assert 1 in v_missing.uncertain_indices

    unknown_abuse = CallTranscript(
        call_id="edge-unknown-spk",
        segments=(
            Segment(
                speaker=Speaker.BORROWER,
                lang="en",
                text="Hello.",
                asr_confidence=0.95,
                start_ms=0,
                end_ms=500,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="This call is recorded.",
                asr_confidence=0.95,
                start_ms=600,
                end_ms=1500,
            ),
            Segment(
                speaker=Speaker.UNKNOWN,
                lang="en",
                text="You shameless defaulter, police will come.",
                asr_confidence=0.95,
                start_ms=1600,
                end_ms=3000,
            ),
        ),
    )
    v_unknown = _engine().evaluate(unknown_abuse)
    assert v_unknown.verdict == VerdictStatus.VIOLATION
    assert "R5" in {v.rule_id for v in v_unknown.violations}


def test_edge_unsupported_language() -> None:
    """Needs R1/R4 implemented: unsupported language routes to NEEDS_REVIEW."""
    call = CallTranscript(
        call_id="edge-fr",
        segments=(
            Segment(
                speaker=Speaker.AGENT,
                lang="fr-FR",
                text="Bonjour monsieur.",
                asr_confidence=0.96,
                start_ms=0,
                end_ms=900,
            ),
        ),
    )
    verdict = _engine().evaluate(call)
    assert verdict.verdict == VerdictStatus.NEEDS_REVIEW
    assert verdict.uncertain_indices == (0,)


def test_edge_duplicate_call_id_via_api(tmp_path: Path) -> None:
    """Needs R1/R4 implemented: duplicate POST /calls produces exactly 1 verdict row."""
    app = create_app(db_path=tmp_path / "dup.db", ruleset_path=RULESET_PATH, num_workers=1)
    call = CallTranscript(
        call_id="edge-dup-1",
        segments=(
            Segment(
                speaker=Speaker.BORROWER,
                lang="en",
                text="Yes.",
                asr_confidence=0.95,
                start_ms=0,
                end_ms=400,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="This call is recorded.",
                asr_confidence=0.95,
                start_ms=500,
                end_ms=1400,
            ),
        ),
    )
    with TestClient(app) as client:
        r1 = client.post("/calls", json=call.model_dump())
        r2 = client.post("/calls", json=call.model_dump())
        assert r1.status_code == 202 and r1.json()["duplicate"] is False
        assert r2.status_code == 202 and r2.json()["duplicate"] is True

        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            health = client.get("/health").json()
            if health["counts"]["pending"] == 0:
                break
            time.sleep(0.05)

        assert client.get("/verdicts/edge-dup-1").status_code == 200
        assert client.get("/health").json()["counts"]["verdicts"] == 1


def test_edge_very_long_call_5000_segments() -> None:
    """Needs R1/R4 implemented: 5,000-segment call completes cleanly with valid evidence."""
    segs = [
        Segment(
            speaker=Speaker.BORROWER,
            lang="en",
            text="Yes go ahead.",
            asr_confidence=0.95,
            start_ms=0,
            end_ms=500,
        ),
        Segment(
            speaker=Speaker.AGENT,
            lang="en",
            text="This call is being recorded for quality purposes.",
            asr_confidence=0.95,
            start_ms=600,
            end_ms=1500,
        ),
    ]
    cursor = 1600
    for i in range(4998):
        segs.append(
            Segment(
                speaker=Speaker.AGENT if i % 2 == 0 else Speaker.BORROWER,
                lang="en",
                text="Thank you for confirming, please hold on.",
                asr_confidence=0.95,
                start_ms=cursor,
                end_ms=cursor + 500,
            )
        )
        cursor += 600

    long_call = CallTranscript(call_id="edge-5000", segments=tuple(segs))
    t0 = time.perf_counter()
    verdict = _engine().evaluate(long_call)
    elapsed = time.perf_counter() - t0
    assert verdict.verdict == VerdictStatus.COMPLIANT
    assert elapsed < 5.0


def test_edge_very_long_call_5000_segments_violation_at_last() -> None:
    """Needs R1/R4 implemented: catches violation only at last segment (index 4999) < 5s."""
    segs = [
        Segment(
            speaker=Speaker.BORROWER,
            lang="en",
            text="Yes go ahead.",
            asr_confidence=0.95,
            start_ms=0,
            end_ms=500,
        ),
        Segment(
            speaker=Speaker.AGENT,
            lang="en",
            text="This call is being recorded for quality purposes.",
            asr_confidence=0.95,
            start_ms=600,
            end_ms=1500,
        ),
    ]
    cursor = 1600
    for i in range(4997):
        segs.append(
            Segment(
                speaker=Speaker.AGENT if i % 2 == 0 else Speaker.BORROWER,
                lang="en",
                text="Please stay on the line for a moment.",
                asr_confidence=0.95,
                start_ms=cursor,
                end_ms=cursor + 500,
            )
        )
        cursor += 600
    segs.append(
        Segment(
            speaker=Speaker.AGENT,
            lang="en",
            text="Stop stalling, you shameless defaulter, police will come.",
            asr_confidence=0.95,
            start_ms=cursor,
            end_ms=cursor + 500,
        )
    )
    assert len(segs) == 5000

    long_call = CallTranscript(call_id="edge-5000-last", segments=tuple(segs))
    t0 = time.perf_counter()
    verdict = _engine().evaluate(long_call)
    elapsed = time.perf_counter() - t0
    assert verdict.verdict == VerdictStatus.VIOLATION
    assert [(v.rule_id, v.evidence_indices) for v in verdict.violations] == [
        ("R5", (4999,))
    ]
    assert elapsed < 5.0


def test_edge_very_long_call_5000_segments_violation_at_first() -> None:
    """Needs R1/R4 implemented: catches violation only at first segment (index 0) < 5s."""
    segs = [
        Segment(
            speaker=Speaker.AGENT,
            lang="en",
            text="Your full account number is 482910349921.",
            asr_confidence=0.95,
            start_ms=0,
            end_ms=500,
        ),
        Segment(
            speaker=Speaker.BORROWER,
            lang="en",
            text="Yes go ahead.",
            asr_confidence=0.95,
            start_ms=600,
            end_ms=1000,
        ),
        Segment(
            speaker=Speaker.AGENT,
            lang="en",
            text="This call is being recorded for quality purposes.",
            asr_confidence=0.95,
            start_ms=1100,
            end_ms=1900,
        ),
    ]
    cursor = 2000
    for i in range(4997):
        segs.append(
            Segment(
                speaker=Speaker.BORROWER if i % 2 == 0 else Speaker.AGENT,
                lang="en",
                text="Please stay on the line for a moment.",
                asr_confidence=0.95,
                start_ms=cursor,
                end_ms=cursor + 500,
            )
        )
        cursor += 600
    assert len(segs) == 5000

    long_call = CallTranscript(call_id="edge-5000-first", segments=tuple(segs))
    t0 = time.perf_counter()
    verdict = _engine().evaluate(long_call)
    elapsed = time.perf_counter() - t0
    assert verdict.verdict == VerdictStatus.VIOLATION
    assert [(v.rule_id, v.evidence_indices) for v in verdict.violations] == [
        ("R3", (0,))
    ]
    assert elapsed < 5.0


def test_adversarial_third_party_answers_agent_leaks_loan_details() -> None:
    """Detects R4 violation when agent discloses loan details right after third-party turn."""
    call = CallTranscript(
        call_id="adv-r4-third-party-leak",
        segments=(
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="This call is being recorded for quality purposes.",
                asr_confidence=0.95,
                start_ms=0,
                end_ms=1100,
            ),
            Segment(
                speaker=Speaker.THIRD_PARTY,
                lang="en",
                text="My brother stepped outside, who is calling?",
                asr_confidence=0.95,
                start_ms=1200,
                end_ms=2300,
            ),
            Segment(
                speaker=Speaker.AGENT,
                lang="en",
                text="His loan account principal and total outstanding balance remain pending.",
                asr_confidence=0.95,
                start_ms=2400,
                end_ms=3800,
            ),
        ),
    )
    verdict = _engine().evaluate(call)
    assert verdict.verdict == VerdictStatus.VIOLATION
    assert [(v.rule_id, v.evidence_indices) for v in verdict.violations] == [
        ("R4", (2,))
    ]
