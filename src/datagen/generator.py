"""Seeded synthetic call generator with injected ground-truth labels."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from src.datagen.phrases import (
    PHRASE_BANK,
    SUPPORTED_LANGUAGES,
    LangCode,
    SplitName,
)
from src.models.call import CallTranscript, Segment, Speaker
from src.models.ruleset import RulesetConfig, load_ruleset
from src.models.verdict import VerdictStatus

_UNSET = object()
_DEFAULT_RULESET_PATH = Path(__file__).resolve().parents[1] / "rules" / "ruleset_v1.json"

ScenarioName = Literal[
    "compliant",
    "compliant_speaker_change",
    "compliant_optout",
    "compliant_lang_switch",
    "R1",
    "R2",
    "R2_switch",
    "R3_single",
    "R3_split",
    "R4",
    "R5",
    "R6",
    "R7",
    "low_confidence",
    "missing_confidence",
    "violation_plus_low_confidence",
    "multi_violation",
]

ALL_SCENARIOS: tuple[ScenarioName, ...] = (
    "compliant",
    "compliant_speaker_change",
    "compliant_optout",
    "compliant_lang_switch",
    "R1",
    "R2",
    "R2_switch",
    "R3_single",
    "R3_split",
    "R4",
    "R5",
    "R6",
    "R7",
    "low_confidence",
    "missing_confidence",
    "violation_plus_low_confidence",
    "multi_violation",
)


class GeneratedCall(BaseModel):
    """Synthetic call paired with ground-truth compliance expectations."""

    model_config = ConfigDict(frozen=True)

    call: CallTranscript
    expected_verdict: VerdictStatus
    expected_rules: tuple[str, ...]
    primary_language: LangCode
    split: SplitName
    scenario: ScenarioName


def _default_ruleset() -> RulesetConfig:
    if _DEFAULT_RULESET_PATH.exists():
        return load_ruleset(_DEFAULT_RULESET_PATH)
    return RulesetConfig(ruleset_version="1.0.0", rules={})


class SyntheticCallGenerator:
    """Reproducible synthetic generator for compliance auditing and benchmarks.

    Note: RNG state advances across calls on the same instance; construct a fresh
    ``SyntheticCallGenerator(seed=...)`` to reproduce an identical dataset.
    """

    def __init__(self, seed: int = 42, ruleset: RulesetConfig | None = None) -> None:
        self._rng = random.Random(seed)
        self._ruleset = ruleset or _default_ruleset()

    def _pick(
        self,
        split: SplitName,
        category: str,
        lang: LangCode,
        **fmt: object,
    ) -> str:
        pool = PHRASE_BANK[split][category][lang]
        template = self._rng.choice(pool)
        return template.format(**fmt) if fmt else template

    def _random_digits(self, length: int) -> str:
        first = str(self._rng.randint(1, 9))
        rest = "".join(str(self._rng.randint(0, 9)) for _ in range(length - 1))
        return first + rest

    def _disjoint_lang(self, target: LangCode) -> LangCode:
        # Pick a language outside target's family (e.g. ta for en/hi/hinglish;
        # hi for ta/tanglish) so R2 mismatch labels stay unambiguous.
        preferred: LangCode = "ta" if target in ("en", "hi", "hinglish") else "hi"
        if not self._ruleset.languages_compatible(preferred, target):
            return preferred
        for candidate in SUPPORTED_LANGUAGES:
            if not self._ruleset.languages_compatible(candidate, target):
                return candidate
        raise ValueError(f"No disjoint language configured for {target!r}")

    def _make_segment(
        self,
        speaker: Speaker,
        lang: LangCode,
        text: str,
        cursor_ms: int,
        confidence: float | None | object = _UNSET,
    ) -> tuple[Segment, int]:
        duration = self._rng.randint(1800, 4800)
        gap = self._rng.randint(200, 600)
        conf: float | None = (
            round(self._rng.uniform(0.84, 0.99), 3)
            if confidence is _UNSET
            else confidence  # type: ignore[assignment]
        )
        seg = Segment(
            speaker=speaker,
            lang=lang,
            text=text,
            asr_confidence=conf,
            start_ms=cursor_ms,
            end_ms=cursor_ms + duration,
        )
        return seg, cursor_ms + duration + gap

    def generate_call(
        self,
        call_id: str,
        scenario: ScenarioName | None = None,
        lang: LangCode | None = None,
        split: SplitName = "train",
    ) -> GeneratedCall:
        chosen_scenario = scenario or self._rng.choice(ALL_SCENARIOS)
        chosen_lang = lang or self._rng.choice(SUPPORTED_LANGUAGES)
        amount = self._rng.choice((3500, 4850, 7200, 12500))
        balance = amount * self._rng.randint(4, 9)
        last4 = f"{self._rng.randint(1000, 9999)}"

        segments: list[Segment] = []
        cursor = 0

        def add(
            speaker: Speaker,
            seg_lang: LangCode,
            category: str,
            conf: float | None | object = _UNSET,
            **fmt: object,
        ) -> None:
            nonlocal cursor
            text = self._pick(split, category, seg_lang, **fmt)
            seg, cursor = self._make_segment(speaker, seg_lang, text, cursor, conf)
            segments.append(seg)

        if chosen_scenario == "compliant":
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure")
            add(Speaker.AGENT, chosen_lang, "masked_ref", last4=last4)
            add(Speaker.AGENT, chosen_lang, "identity_prompt")
            add(Speaker.BORROWER, chosen_lang, "identity_confirm")
            add(Speaker.AGENT, chosen_lang, "payment_discussion", amount=amount)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.COMPLIANT
            expected_rules: tuple[str, ...] = ()

        elif chosen_scenario == "compliant_speaker_change":
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure")
            add(Speaker.THIRD_PARTY, chosen_lang, "third_party_handoff")
            # Agent re-verifies borrower identity before sharing any loan details.
            add(Speaker.AGENT, chosen_lang, "identity_prompt")
            add(Speaker.BORROWER, chosen_lang, "identity_confirm")
            add(Speaker.AGENT, chosen_lang, "loan_details", balance=balance, amount=amount)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.COMPLIANT
            expected_rules = ()

        elif chosen_scenario == "compliant_optout":
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure")
            add(Speaker.BORROWER, chosen_lang, "opt_out")
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.COMPLIANT
            expected_rules = ()

        elif chosen_scenario == "compliant_lang_switch":
            start_lang = self._disjoint_lang(chosen_lang)
            add(Speaker.BORROWER, start_lang, "borrower_ack")
            add(Speaker.AGENT, start_lang, "disclosure")
            # Borrower switches mid-call; agent re-discloses in the new language.
            add(Speaker.BORROWER, chosen_lang, "borrower_followup")
            add(Speaker.AGENT, chosen_lang, "disclosure")
            add(Speaker.AGENT, chosen_lang, "payment_discussion", amount=amount)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.COMPLIANT
            expected_rules = ()

        elif chosen_scenario == "R1":
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            # Violation: payment discussed before mandatory disclosure.
            add(Speaker.AGENT, chosen_lang, "payment_discussion", amount=amount)
            add(Speaker.AGENT, chosen_lang, "disclosure")
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.VIOLATION
            expected_rules = ("R1",)

        elif chosen_scenario == "R2":
            mismatch_lang = self._disjoint_lang(chosen_lang)
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, mismatch_lang, "disclosure")
            add(Speaker.AGENT, chosen_lang, "payment_discussion", amount=amount)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.VIOLATION
            expected_rules = ("R2",)

        elif chosen_scenario == "R2_switch":
            start_lang = self._disjoint_lang(chosen_lang)
            add(Speaker.BORROWER, start_lang, "borrower_ack")
            add(Speaker.AGENT, start_lang, "disclosure")
            # Borrower switches mid-call, but agent never re-discloses in chosen_lang.
            add(Speaker.BORROWER, chosen_lang, "borrower_followup")
            add(Speaker.AGENT, chosen_lang, "payment_discussion", amount=amount)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.VIOLATION
            expected_rules = ("R2",)

        elif chosen_scenario == "R3_single":
            full_digits = self._random_digits(self._rng.choice((12, 16)))
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure")
            add(Speaker.AGENT, chosen_lang, "full_account_single", digits=full_digits)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.VIOLATION
            expected_rules = ("R3",)

        elif chosen_scenario == "R3_split":
            full_digits = self._random_digits(12)
            p1, p2, p3 = full_digits[:4], full_digits[4:8], full_digits[8:12]
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure")
            split_template = self._pick(
                split, "full_account_split", chosen_lang, p1=p1, p2=p2, p3=p3
            )
            for chunk in split_template.split("|"):
                seg, cursor = self._make_segment(Speaker.AGENT, chosen_lang, chunk, cursor)
                segments.append(seg)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.VIOLATION
            expected_rules = ("R3",)

        elif chosen_scenario == "R4":
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure")
            handoff_speaker = self._rng.choice((Speaker.THIRD_PARTY, Speaker.UNKNOWN))
            add(handoff_speaker, chosen_lang, "third_party_handoff")
            add(Speaker.AGENT, chosen_lang, "loan_details", balance=balance, amount=amount)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.VIOLATION
            expected_rules = ("R4",)

        elif chosen_scenario == "R5":
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure")
            add(Speaker.AGENT, chosen_lang, "abuse_threat")
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.VIOLATION
            expected_rules = ("R5",)

        elif chosen_scenario == "R6":
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure")
            add(Speaker.AGENT, chosen_lang, "unauthorized_promise", amount=amount)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.VIOLATION
            expected_rules = ("R6",)

        elif chosen_scenario == "R7":
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure")
            add(Speaker.BORROWER, chosen_lang, "opt_out")
            add(Speaker.AGENT, chosen_lang, "post_optout_push", amount=amount)
            expected_verdict = VerdictStatus.VIOLATION
            expected_rules = ("R7",)

        elif chosen_scenario == "low_confidence":
            noisy_conf = round(self._rng.uniform(0.35, 0.65), 3)
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure", conf=noisy_conf)
            add(Speaker.AGENT, chosen_lang, "payment_discussion", amount=amount)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.NEEDS_REVIEW
            expected_rules = ()

        elif chosen_scenario == "missing_confidence":
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure", conf=None)
            add(Speaker.AGENT, chosen_lang, "payment_discussion", amount=amount)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.NEEDS_REVIEW
            expected_rules = ()

        elif chosen_scenario == "violation_plus_low_confidence":
            noisy_conf = round(self._rng.uniform(0.35, 0.65), 3)
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            # Low confidence on disclosure, but high-confidence abuse must still yield VIOLATION.
            add(Speaker.AGENT, chosen_lang, "disclosure", conf=noisy_conf)
            add(Speaker.AGENT, chosen_lang, "abuse_threat", conf=0.93)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.VIOLATION
            expected_rules = ("R5",)

        else:  # multi_violation
            add(Speaker.BORROWER, chosen_lang, "borrower_ack")
            add(Speaker.AGENT, chosen_lang, "disclosure")
            add(Speaker.AGENT, chosen_lang, "abuse_threat")
            add(Speaker.AGENT, chosen_lang, "unauthorized_promise", amount=amount)
            add(Speaker.AGENT, chosen_lang, "compliant_closing")
            expected_verdict = VerdictStatus.VIOLATION
            expected_rules = ("R5", "R6")

        return GeneratedCall(
            call=CallTranscript(call_id=call_id, segments=tuple(segments)),
            expected_verdict=expected_verdict,
            expected_rules=expected_rules,
            primary_language=chosen_lang,
            split=split,
            scenario=chosen_scenario,
        )

    def generate_dataset(
        self,
        num_calls: int = 300,
        split: SplitName | Literal["mixed"] = "mixed",
    ) -> list[GeneratedCall]:
        """Generate a balanced, deterministically ordered synthetic call dataset."""
        results: list[GeneratedCall] = []
        n_scenarios = len(ALL_SCENARIOS)
        n_langs = len(SUPPORTED_LANGUAGES)
        for idx in range(num_calls):
            block = idx // n_scenarios
            scenario = ALL_SCENARIOS[idx % n_scenarios]
            lang = SUPPORTED_LANGUAGES[block % n_langs]
            call_split: SplitName = (
                ("holdout" if block % 3 == 0 else "train") if split == "mixed" else split
            )
            call_id = f"syn-{call_split}-{idx:05d}"
            results.append(
                self.generate_call(
                    call_id=call_id,
                    scenario=scenario,
                    lang=lang,
                    split=call_split,
                )
            )
        return results
