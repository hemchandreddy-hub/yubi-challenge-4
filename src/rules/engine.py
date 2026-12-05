"""Rule engine orchestrating policy rules R1-R7 with invariant enforcement."""

from __future__ import annotations

from collections.abc import Sequence

from src.models.call import CallTranscript
from src.models.ruleset import RulesetConfig
from src.models.verdict import AuditVerdict, VerdictStatus, Violation
from src.rules.base import BaseRule
from src.rules.r1_disclosure_order import R1DisclosureOrderRule
from src.rules.r2_disclosure_language import R2DisclosureLanguageRule
from src.rules.r3_account_number import R3AccountNumberRule
from src.rules.r4_third_party_leak import R4ThirdPartyLeakRule
from src.rules.r5_abuse import R5AbuseRule
from src.rules.r6_promises import R6PromisesRule
from src.rules.r7_stop_after_optout import R7StopAfterOptOutRule
from src.rules.translator import OfflineKeywordTranslator, Translator


def default_rules() -> tuple[BaseRule, ...]:
    """Instantiate the standard R1-R7 rule set."""
    return (
        R1DisclosureOrderRule(),
        R2DisclosureLanguageRule(),
        R3AccountNumberRule(),
        R4ThirdPartyLeakRule(),
        R5AbuseRule(),
        R6PromisesRule(),
        R7StopAfterOptOutRule(),
    )


class RuleEngine:
    """Deterministic compliance engine enforcing I3, I5, I6, and I7."""

    def __init__(
        self,
        ruleset: RulesetConfig,
        translator: Translator | None = None,
        rules: Sequence[BaseRule] | None = None,
    ) -> None:
        self.ruleset = ruleset
        self.translator = translator or OfflineKeywordTranslator()
        candidate_rules = default_rules() if rules is None else tuple(rules)
        # Sort by rule_id so verdict output is deterministic regardless of input order (I3).
        self.rules: tuple[BaseRule, ...] = tuple(
            sorted(
                (r for r in candidate_rules if ruleset.is_rule_enabled(r.rule_id)),
                key=lambda r: r.rule_id,
            )
        )

    def evaluate(self, call: CallTranscript) -> AuditVerdict:
        n_segments = len(call.segments)
        if n_segments == 0:
            return AuditVerdict(
                call_id=call.call_id,
                verdict=VerdictStatus.NEEDS_REVIEW,
                review_reason="empty_transcript",
                ruleset_version=self.ruleset.ruleset_version,
            )

        all_violations: list[Violation] = []
        uncertain: set[int] = set()

        # Unsupported languages cannot be verified as compliant; route to review (I6).
        for idx, seg in enumerate(call.segments):
            base_lang = self.ruleset.normalize_lang_tag(seg.lang)
            if base_lang != "unknown" and not self.ruleset.is_supported_language(seg.lang):
                uncertain.add(idx)

        for rule in self.rules:
            evaluation = rule.evaluate(call, self.translator, self.ruleset)
            for violation in evaluation.violations:
                for idx in violation.evidence_indices:
                    if idx < 0 or idx >= n_segments:
                        raise ValueError(
                            f"Rule {rule.rule_id} emitted out-of-bounds evidence index "
                            f"{idx} for call {call.call_id!r} ({n_segments} segments)"
                        )
                all_violations.append(violation)

            for idx in evaluation.uncertain_indices:
                if idx < 0 or idx >= n_segments:
                    raise ValueError(
                        f"Rule {rule.rule_id} emitted out-of-bounds uncertain index "
                        f"{idx} for call {call.call_id!r} ({n_segments} segments)"
                    )
                uncertain.add(idx)

        sorted_violations = tuple(
            sorted(all_violations, key=lambda v: (v.rule_id, v.evidence_indices))
        )
        sorted_uncertain = tuple(sorted(uncertain))

        if sorted_violations:
            verdict = VerdictStatus.VIOLATION
        elif sorted_uncertain:
            verdict = VerdictStatus.NEEDS_REVIEW
        else:
            verdict = VerdictStatus.COMPLIANT

        return AuditVerdict(
            call_id=call.call_id,
            verdict=verdict,
            violations=sorted_violations,
            uncertain_indices=sorted_uncertain,
            ruleset_version=self.ruleset.ruleset_version,
        )
