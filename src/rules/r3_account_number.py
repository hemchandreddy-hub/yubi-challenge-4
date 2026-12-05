"""Rule R3: No full account or ID numbers spoken (single or split segments)."""

from __future__ import annotations

import re

from src.models.call import CallTranscript
from src.models.ruleset import RulesetConfig
from src.models.verdict import Violation
from src.rules.base import BaseRule, RuleEvaluation, is_uncertain, matches_concept
from src.rules.translator import Translator

_DIGIT_GROUP_RE = re.compile(r"\d+(?:[\s-]+\d+)*")
_NON_ACCOUNT_PREFIX_RE = re.compile(
    r"(?:\b(?:rs\.?|inr|rupees|pincode|pin\s*code|pin|zip|dob|born|year|date|otp|"
    r"jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|[₹$])[\s:]*$",
    re.IGNORECASE,
)


def _extract_single_full_runs(text: str, min_digits: int, max_digits: int) -> list[str]:
    runs: list[str] = []
    for match in _DIGIT_GROUP_RE.finditer(text):
        digits = re.sub(r"\D", "", match.group(0))
        if min_digits <= len(digits) <= max_digits:
            runs.append(digits)
    return runs


def _extract_split_chunks(text: str, min_full: int) -> list[str]:
    # Only consider 3..min_full-1 digit groups that are not preceded by currency,
    # pincode, or date markers so normal amounts and balances cannot falsely combine.
    chunks: list[str] = []
    for match in _DIGIT_GROUP_RE.finditer(text):
        digits = re.sub(r"\D", "", match.group(0))
        if not (3 <= len(digits) < min_full):
            continue
        prefix_window = text[max(0, match.start() - 24) : match.start()]
        if _NON_ACCOUNT_PREFIX_RE.search(prefix_window):
            continue
        chunks.append(digits)
    return chunks


class R3AccountNumberRule(BaseRule):
    """R3: Forbids speaking full account/ID numbers in one or across segments."""

    rule_id = "R3"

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
        min_d = ruleset.account_number_min_digits
        max_d = ruleset.account_number_max_digits
        window = ruleset.account_split_window_segments

        single_flagged: set[int] = set()
        chunk_records: list[tuple[int, str, bool]] = []

        for idx, seg in enumerate(call.segments):
            full_runs = _extract_single_full_runs(seg.text, min_d, max_d)
            if full_runs:
                single_flagged.add(idx)
                if is_uncertain(seg, threshold):
                    uncertain.append(idx)
                else:
                    violations.append(
                        Violation(
                            rule_id=self.rule_id,
                            severity=severity,
                            evidence_indices=(idx,),
                            reason=f"Full {len(full_runs[0])}-digit account/ID number spoken",
                        )
                    )
                continue

            chunks = _extract_split_chunks(seg.text, min_d)
            if chunks:
                has_ctx = matches_concept(seg, "account_context", ruleset, translator)
                chunk_records.append((idx, "".join(chunks), has_ctx))

        # Check consecutive same-speaker chunk records within the configured window.
        n_chunks = len(chunk_records)
        used_windows: set[tuple[int, ...]] = set()
        for start in range(n_chunks):
            start_idx, combined, has_ctx = chunk_records[start]
            if start_idx in single_flagged:
                continue
            speaker = call.segments[start_idx].speaker
            indices = [start_idx]

            for nxt in range(start + 1, n_chunks):
                nxt_idx, nxt_digits, nxt_ctx = chunk_records[nxt]
                if nxt_idx in single_flagged:
                    break
                if call.segments[nxt_idx].speaker != speaker:
                    break
                if nxt_idx - indices[-1] > window:
                    break

                indices.append(nxt_idx)
                combined += nxt_digits
                has_ctx = has_ctx or nxt_ctx

                if len(combined) > max_d:
                    break
                if len(combined) >= min_d and has_ctx:
                    ev = tuple(indices)
                    if ev not in used_windows:
                        used_windows.add(ev)
                        if any(is_uncertain(call.segments[i], threshold) for i in ev):
                            uncertain.extend(
                                i for i in ev if is_uncertain(call.segments[i], threshold)
                            )
                        else:
                            violations.append(
                                Violation(
                                    rule_id=self.rule_id,
                                    severity=severity,
                                    evidence_indices=ev,
                                    reason=(
                                        f"Full {len(combined)}-digit account/ID number "
                                        f"split across segments {ev}"
                                    ),
                                )
                            )
                    break

        return RuleEvaluation(
            violations=tuple(violations),
            uncertain_indices=tuple(uncertain),
        )
