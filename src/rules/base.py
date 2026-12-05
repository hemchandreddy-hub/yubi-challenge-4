"""Base policy rule contract and shared deterministic matching helpers."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import lru_cache

from src.models.call import CallTranscript, Segment
from src.models.ruleset import RulesetConfig
from src.models.verdict import Violation
from src.rules.translator import Translator


@dataclass(frozen=True)
class RuleEvaluation:
    """Output from evaluating one policy rule over a call."""

    violations: tuple[Violation, ...] = ()
    # Rule-critical segment indices whose ASR confidence was missing or too low.
    uncertain_indices: tuple[int, ...] = ()


class BaseRule(ABC):
    """Abstract interface implemented by every independent policy rule (R1-R7)."""

    rule_id: str

    @abstractmethod
    def evaluate(
        self,
        call: CallTranscript,
        translator: Translator,
        ruleset: RulesetConfig,
    ) -> RuleEvaluation:
        """Evaluate the call deterministically and return violations + uncertain indices."""


def is_uncertain(segment: Segment, threshold: float) -> bool:
    """Return True if segment confidence is missing or below the ruleset threshold."""
    return segment.asr_confidence is None or segment.asr_confidence < threshold


@lru_cache(maxsize=512)
def _ascii_phrase_pattern(cue: str) -> re.Pattern[str]:
    # Enforce non-alphanumeric boundaries for ASCII cues so e.g. "emi" never
    # matches inside "reminder" or "due" inside "reduce".
    return re.compile(rf"(?:^|[^a-z0-9]){re.escape(cue)}(?:$|[^a-z0-9])")


def contains_cue(normalized_text: str, cue: str) -> bool:
    """Check whether a normalized utterance contains a configured cue phrase."""
    if not cue or not normalized_text:
        return False
    if cue.isascii():
        return _ascii_phrase_pattern(cue).search(normalized_text) is not None
    return cue in normalized_text


def matches_concept(
    segment: Segment,
    concept_name: str,
    ruleset: RulesetConfig,
    translator: Translator,
) -> bool:
    """Match a segment against a configured concept across its language family."""
    concept_map = ruleset.concepts.get(concept_name, {})
    if not concept_map:
        return False

    enriched = translator.translate_to_english(segment.text, segment.lang)
    if not enriched:
        return False

    base_lang = ruleset.normalize_lang_tag(segment.lang)
    candidate_langs = ("common", "en", base_lang, segment.lang.strip().lower())
    seen: set[str] = set()
    for lang_key in candidate_langs:
        if lang_key in seen:
            continue
        seen.add(lang_key)
        for cue in concept_map.get(lang_key, ()):
            if contains_cue(enriched, cue.lower()):
                return True
    return False
