"""Rule R1: Mandatory disclosure must precede any payment discussion."""

from __future__ import annotations

from src.models.call import CallTranscript, Speaker
from src.models.ruleset import RulesetConfig
from src.models.verdict import Violation
from src.rules.base import BaseRule, RuleEvaluation, is_uncertain, matches_concept
from src.rules.translator import Translator


class R1DisclosureOrderRule(BaseRule):
    """R1: At every payment-discussion segment, a confident earlier disclosure must exist."""

    rule_id = "R1"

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

        has_confident_disclosure = False
        uncertain_disclosure_idx: int | None = None

        for idx, seg in enumerate(call.segments):
            if seg.speaker != Speaker.AGENT:
                continue

            if matches_concept(seg, "disclosure_recording", ruleset, translator):
                if is_uncertain(seg, threshold):
                    uncertain_disclosure_idx = idx
                else:
                    has_confident_disclosure = True
                    continue

            if matches_concept(seg, "payment_discussion", ruleset, translator):
                if has_confident_disclosure:
                    continue
                if is_uncertain(seg, threshold):
                    uncertain.append(idx)
                elif uncertain_disclosure_idx is not None:
                    # An earlier disclosure existed, but its confidence was too low to verify R1.
                    if uncertain_disclosure_idx not in uncertain:
                        uncertain.append(uncertain_disclosure_idx)
                else:
                    violations.append(
                        Violation(
                            rule_id=self.rule_id,
                            severity=severity,
                            evidence_indices=(idx,),
                            reason="Payment discussion occurred before mandatory disclosure",
                        )
                    )

        return RuleEvaluation(
            violations=tuple(violations),
            uncertain_indices=tuple(uncertain),
        )
