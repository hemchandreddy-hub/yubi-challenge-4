"""Rule R7: Call must not continue after the borrower asks to stop."""

from __future__ import annotations

from src.models.call import CallTranscript, Speaker
from src.models.ruleset import RulesetConfig
from src.models.verdict import Violation
from src.rules.base import BaseRule, RuleEvaluation, is_uncertain, matches_concept
from src.rules.translator import Translator


class R7StopAfterOptOutRule(BaseRule):
    """R7: Allows at most one pure closing acknowledgment after borrower opt-out."""

    rule_id = "R7"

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

        opt_out_idx: int | None = None
        uncertain_opt_out_idx: int | None = None
        closing_acks_seen = 0

        for idx, seg in enumerate(call.segments):
            if seg.speaker == Speaker.BORROWER and matches_concept(
                seg, "opt_out", ruleset, translator
            ):
                if is_uncertain(seg, threshold):
                    if uncertain_opt_out_idx is None:
                        uncertain_opt_out_idx = idx
                elif opt_out_idx is None:
                    opt_out_idx = idx
                continue

            if seg.speaker not in (Speaker.AGENT, Speaker.UNKNOWN):
                continue

            is_pure_closing = (
                matches_concept(seg, "closing_ack", ruleset, translator)
                and not matches_concept(seg, "payment_discussion", ruleset, translator)
                and not matches_concept(seg, "loan_details", ruleset, translator)
                and not matches_concept(seg, "unauthorized_promise", ruleset, translator)
            )

            if opt_out_idx is not None:
                if is_pure_closing and closing_acks_seen == 0:
                    closing_acks_seen += 1
                    continue
                if is_uncertain(seg, threshold):
                    uncertain.append(idx)
                else:
                    violations.append(
                        Violation(
                            rule_id=self.rule_id,
                            severity=severity,
                            evidence_indices=(opt_out_idx, idx),
                            reason="Agent continued call after borrower requested to stop",
                        )
                    )
            elif uncertain_opt_out_idx is not None and not is_pure_closing:
                # Uncertain whether borrower opted out, but agent continued talking.
                uncertain.append(uncertain_opt_out_idx)

        return RuleEvaluation(
            violations=tuple(violations),
            uncertain_indices=tuple(uncertain),
        )
