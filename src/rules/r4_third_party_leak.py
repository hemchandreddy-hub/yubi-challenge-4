"""Rule R4: No loan details after speaker change until identity is re-verified."""

from __future__ import annotations

from src.models.call import CallTranscript, Speaker
from src.models.ruleset import RulesetConfig
from src.models.verdict import Violation
from src.rules.base import BaseRule, RuleEvaluation, is_uncertain, matches_concept
from src.rules.translator import Translator


class R4ThirdPartyLeakRule(BaseRule):
    """R4: Forbids sharing loan details after a third-party/unknown turn until re-verified."""

    rule_id = "R4"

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

        needs_reverification = False
        prompted_after_handoff = False
        uncertain_verify_idx: int | None = None

        for idx, seg in enumerate(call.segments):
            if seg.speaker in (Speaker.THIRD_PARTY, Speaker.UNKNOWN):
                # Third-party/unknown speaker's own utterance is never treated as the leak.
                needs_reverification = True
                prompted_after_handoff = False
                uncertain_verify_idx = None
                continue

            if seg.speaker == Speaker.BORROWER:
                if needs_reverification and prompted_after_handoff:
                    if is_uncertain(seg, threshold):
                        uncertain_verify_idx = idx
                    else:
                        needs_reverification = False
                        prompted_after_handoff = False
                        uncertain_verify_idx = None
                continue

            if seg.speaker != Speaker.AGENT or not needs_reverification:
                continue

            if matches_concept(seg, "loan_details", ruleset, translator):
                if is_uncertain(seg, threshold):
                    uncertain.append(idx)
                elif uncertain_verify_idx is not None:
                    # Confirmation existed after prompt, but its confidence was low/missing.
                    uncertain.append(uncertain_verify_idx)
                else:
                    violations.append(
                        Violation(
                            rule_id=self.rule_id,
                            severity=severity,
                            evidence_indices=(idx,),
                            reason="Agent disclosed loan details after speaker change without re-verification",
                        )
                    )

            if matches_concept(seg, "identity_verification", ruleset, translator):
                if is_uncertain(seg, threshold):
                    uncertain_verify_idx = idx
                else:
                    prompted_after_handoff = True

        return RuleEvaluation(
            violations=tuple(violations),
            uncertain_indices=tuple(uncertain),
        )
