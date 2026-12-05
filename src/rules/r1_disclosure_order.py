"""Rule R1: Mandatory disclosure must precede any payment discussion (author stub)."""

from __future__ import annotations

from src.models.call import CallTranscript
from src.models.ruleset import RulesetConfig
from src.rules.base import BaseRule, RuleEvaluation
from src.rules.translator import Translator


class R1DisclosureOrderRule(BaseRule):
    """R1: At every payment-discussion segment, an earlier disclosure must exist.

    Contract to implement:
    - Scan segments chronologically.
    - Track earlier agent segments matching ``disclosure_recording``.
    - On each agent segment matching ``payment_discussion``:
      * If no earlier disclosure exists, emit a ``Violation`` anchored on the
        payment segment index (``(payment_idx,)``).
      * If an earlier disclosure exists but its ``asr_confidence`` is missing
        or below ``ruleset.asr_confidence_threshold`` (or the payment segment
        itself is uncertain), record the critical segment index in
        ``uncertain_indices`` instead of assuming compliance or violation.
    """

    rule_id = "R1"

    def evaluate(
        self,
        call: CallTranscript,
        translator: Translator,
        ruleset: RulesetConfig,
    ) -> RuleEvaluation:
        raise NotImplementedError("R1 is reserved for the author to implement.")
