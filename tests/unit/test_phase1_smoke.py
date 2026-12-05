"""Phase 1 smoke tests for models, ruleset config, and synthetic data generator."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.datagen.generator import ALL_SCENARIOS, SyntheticCallGenerator
from src.datagen.phrases import PHRASE_BANK, SUPPORTED_LANGUAGES
from src.models.call import CallTranscript, Segment, Speaker
from src.models.ruleset import RulesetConfig
from src.models.verdict import AuditVerdict, Severity, VerdictStatus, Violation


def test_phrase_bank_categories_and_languages_match_across_splits() -> None:
    train_categories = set(PHRASE_BANK["train"].keys())
    holdout_categories = set(PHRASE_BANK["holdout"].keys())
    assert train_categories == holdout_categories

    for split in ("train", "holdout"):
        for category, by_lang in PHRASE_BANK[split].items():
            assert set(by_lang.keys()) == set(SUPPORTED_LANGUAGES), (
                f"Language mismatch in {split}/{category}"
            )
            for lang, templates in by_lang.items():
                assert len(templates) >= 1, f"Empty templates in {split}/{category}/{lang}"
                if category == "full_account_split":
                    for tmpl in templates:
                        assert "|" in tmpl, f"Missing '|' separator in {split}/{lang}: {tmpl}"


def test_generate_300_calls_covers_every_scenario_split_and_language() -> None:
    calls = SyntheticCallGenerator(seed=42).generate_dataset(num_calls=300, split="mixed")
    assert len(calls) == 300

    seen_scenario_split = {(c.scenario, c.split) for c in calls}
    for scenario in ALL_SCENARIOS:
        for split in ("train", "holdout"):
            assert (scenario, split) in seen_scenario_split, (
                f"Missing ({scenario}, {split}) in 300-call mixed dataset"
            )

    seen_triples = {(c.scenario, c.primary_language, c.split) for c in calls}
    for scenario in ALL_SCENARIOS:
        for lang in SUPPORTED_LANGUAGES:
            for split in ("train", "holdout"):
                assert (scenario, lang, split) in seen_triples, (
                    f"Missing ({scenario}, {lang}, {split}) in 300-call mixed dataset"
                )


def test_same_seed_on_fresh_generator_is_identical() -> None:
    batch_a = SyntheticCallGenerator(seed=123).generate_dataset(num_calls=60, split="mixed")
    batch_b = SyntheticCallGenerator(seed=123).generate_dataset(num_calls=60, split="mixed")
    assert batch_a == batch_b


def test_missing_confidence_scenario_emits_none_confidence() -> None:
    gen = SyntheticCallGenerator(seed=7)
    generated = gen.generate_call("c-miss", scenario="missing_confidence", lang="en")
    assert generated.expected_verdict == VerdictStatus.NEEDS_REVIEW
    assert any(seg.asr_confidence is None for seg in generated.call.segments)


def test_verdict_runtime_validators_enforce_i6_and_precedence() -> None:
    violation = Violation(
        rule_id="R5", severity=Severity.CRITICAL, evidence_indices=(1,), reason="abuse"
    )

    with pytest.raises(ValidationError):
        AuditVerdict(
            call_id="c1",
            verdict=VerdictStatus.COMPLIANT,
            uncertain_indices=(0,),
            ruleset_version="1.0.0",
        )

    with pytest.raises(ValidationError):
        AuditVerdict(
            call_id="c2",
            verdict=VerdictStatus.NEEDS_REVIEW,
            violations=(violation,),
            uncertain_indices=(0,),
            ruleset_version="1.0.0",
        )

    with pytest.raises(ValidationError):
        AuditVerdict(
            call_id="c3",
            verdict=VerdictStatus.NEEDS_REVIEW,
            ruleset_version="1.0.0",
        )

    empty_review = AuditVerdict(
        call_id="c4",
        verdict=VerdictStatus.NEEDS_REVIEW,
        review_reason="empty_transcript",
        ruleset_version="1.0.0",
    )
    assert empty_review.verdict == VerdictStatus.NEEDS_REVIEW


def test_language_tag_normalization_before_compatibility_check() -> None:
    cfg = RulesetConfig(ruleset_version="1.0.0", rules={})
    assert cfg.is_supported_language("en-IN")
    assert cfg.is_supported_language("ta_IN")
    assert not cfg.is_supported_language("fr-FR")

    assert cfg.languages_compatible("en-IN", "en")
    assert cfg.languages_compatible("en-IN", "hinglish")
    assert not cfg.languages_compatible("en-IN", "ta-IN")
    assert not cfg.languages_compatible("hi-IN", "tanglish")


def test_call_transcript_accepts_empty_and_unsupported_edge_cases() -> None:
    empty = CallTranscript(call_id="empty-1", segments=())
    assert len(empty.segments) == 0

    seg = Segment(
        speaker=Speaker.UNKNOWN,
        lang="  FR-CA ",
        text="",
        asr_confidence=None,
        start_ms=0,
        end_ms=0,
    )
    assert seg.lang == "fr-ca"
    assert seg.asr_confidence is None
