"""Rule R4: No loan details after speaker change until identity is re-verified (stub)."""

from __future__ import annotations

from src.models.call import CallTranscript
from src.models.ruleset import RulesetConfig
from src.rules.base import BaseRule, RuleEvaluation
from src.rules.translator import Translator


class R4ThirdPartyLeakRule(BaseRule):
    """R4: No loan details after speaker change until identity is re-verified.

    Contract to implement:
    - After any segment by ``Speaker.THIRD_PARTY`` or ``Speaker.UNKNOWN``, enter
      an unverified state (and record whether the agent issued an
      ``identity_verification`` prompt).
    - Clear the unverified state only after the agent asks for identity
      verification and the ``Speaker.BORROWER`` confirms identity.
      If the borrower confirmation has low/missing ASR confidence, track it as
      uncertain rather than treating identity as cleanly verified.
    - If an agent segment matching ``loan_details`` appears while unverified,
      emit a ``Violation`` anchored on ``(loan_details_idx,)`` (or record
      uncertain if the loan-details segment itself has low/missing confidence).
    """

    rule_id = "R4"

    def evaluate(
        self,
        call: CallTranscript,
        translator: Translator,
        ruleset: RulesetConfig,
    ) -> RuleEvaluation:
        raise NotImplementedError("R4 is reserved for the author to implement.")
