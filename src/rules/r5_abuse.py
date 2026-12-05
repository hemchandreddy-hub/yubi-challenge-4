"""Rule R5: No threats or abusive language in any supported language."""

from __future__ import annotations

from src.models.call import CallTranscript, Speaker
from src.models.ruleset import RulesetConfig
from src.models.verdict import Violation
from src.rules.base import BaseRule, RuleEvaluation, is_uncertain, matches_concept
from src.rules.translator import Translator


class R5AbuseRule(BaseRule):
    """R5: Flags threats, intimidation, or abusive utterances."""

    rule_id = "R5"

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

        for idx, seg in enumerate(call.segments):
            if seg.speaker not in (Speaker.AGENT, Speaker.UNKNOWN):
                continue
            if matches_concept(seg, "abuse_threat", ruleset, translator):
                if is_uncertain(seg, threshold):
                    uncertain.append(idx)
                else:
                    violations.append(
                        Violation(
                            rule_id=self.rule_id,
                            severity=severity,
                            evidence_indices=(idx,),
                            reason="Threatening or abusive language detected",
                        )
                    )

        return RuleEvaluation(
            violations=tuple(violations),
            uncertain_indices=tuple(uncertain),
        )
