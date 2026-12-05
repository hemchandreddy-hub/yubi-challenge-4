"""Rule R2: Disclosure must match the borrower's active language at payment time."""

from __future__ import annotations

from src.models.call import CallTranscript, Speaker
from src.models.ruleset import RulesetConfig
from src.models.verdict import Violation
from src.rules.base import BaseRule, RuleEvaluation, is_uncertain, matches_concept
from src.rules.translator import Translator


class R2DisclosureLanguageRule(BaseRule):
    """R2: At every payment-discussion segment, verify recent disclosure language.

    Checks that the most recent earlier disclosure is language-compatible with
    the borrower's most recent language. Missing borrower context or low ASR
    confidence on critical segments yields ``uncertain_indices`` (NEEDS_REVIEW).
    Missing disclosure before payment is left to R1 so R1 and R2 stay independent.
    """

    rule_id = "R2"

    def evaluate(
        self,
        call: CallTranscript,
        translator: Translator,
        ruleset: RulesetConfig,
    ) -> RuleEvaluation:
        violations: list[Violation] = []
        uncertain: list[int] = []
        threshold = ruleset.asr_confidence_threshold
        severity = ruleset.get_severity(self.rule_id)

        latest_disclosure_idx: int | None = None
        latest_borrower_idx: int | None = None

        for idx, seg in enumerate(call.segments):
            if seg.speaker == Speaker.BORROWER:
                latest_borrower_idx = idx

            if seg.speaker == Speaker.AGENT and matches_concept(
                seg, "disclosure_recording", ruleset, translator
            ):
                latest_disclosure_idx = idx

            if seg.speaker == Speaker.AGENT and matches_concept(
                seg, "payment_discussion", ruleset, translator
            ):
                # R1 owns missing-disclosure violations so R1 and R2 stay independent.
                if latest_disclosure_idx is None:
                    continue

                if is_uncertain(seg, threshold):
                    uncertain.append(idx)
                    continue

                d_seg = call.segments[latest_disclosure_idx]
                if is_uncertain(d_seg, threshold):
                    uncertain.append(latest_disclosure_idx)
                    continue

                # No borrower turn yet => cannot verify borrower's active language.
                if latest_borrower_idx is None:
                    uncertain.append(idx)
                    continue

                b_seg = call.segments[latest_borrower_idx]
                if is_uncertain(b_seg, threshold):
                    uncertain.append(latest_borrower_idx)
                    continue

                d_base = ruleset.normalize_lang_tag(d_seg.lang)
                b_base = ruleset.normalize_lang_tag(b_seg.lang)
                if d_base == "unknown" or b_base == "unknown":
                    if d_base == "unknown":
                        uncertain.append(latest_disclosure_idx)
                    if b_base == "unknown":
                        uncertain.append(latest_borrower_idx)
                    continue

                if not ruleset.languages_compatible(d_seg.lang, b_seg.lang):
                    violations.append(
                        Violation(
                            rule_id=self.rule_id,
                            severity=severity,
                            evidence_indices=(latest_disclosure_idx, idx),
                            reason=(
                                f"Disclosure in '{d_seg.lang}' is incompatible with "
                                f"borrower language '{b_seg.lang}' at payment talk"
                            ),
                        )
                    )

        return RuleEvaluation(
            violations=tuple(violations),
            uncertain_indices=tuple(uncertain),
        )
