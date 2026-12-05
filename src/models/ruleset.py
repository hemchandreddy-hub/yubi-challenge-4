"""Configurable policy ruleset schema and loader."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.models.verdict import Severity


class RuleSetting(BaseModel):
    """Per-rule enable flag and assigned violation severity."""

    model_config = ConfigDict(frozen=True)

    enabled: bool = True
    severity: Severity


class RulesetConfig(BaseModel):
    """Versioned policy configuration loaded by the rule engine."""

    model_config = ConfigDict(frozen=True)

    ruleset_version: str = Field(..., min_length=1)
    asr_confidence_threshold: float = Field(default=0.75, ge=0.0, le=1.0)
    supported_languages: tuple[str, ...] = ("en", "hi", "ta", "hinglish", "tanglish")
    rules: dict[str, RuleSetting]
    # Digit-run bounds for detecting spoken full account/ID numbers (R3).
    account_number_min_digits: int = Field(default=10, ge=6)
    account_number_max_digits: int = Field(default=18, ge=6)
    # Maximum segment gap allowed when joining split digit chunks (R3).
    account_split_window_segments: int = Field(default=3, ge=1)
    # Language equivalence groups so code-switched tags (hinglish/tanglish) share
    # one source of truth between R2 and synthetic data generation.
    language_families: dict[str, tuple[str, ...]] = Field(
        default_factory=lambda: {
            "en": ("en",),
            "hi": ("hi",),
            "ta": ("ta",),
            "hinglish": ("hi", "en", "hinglish"),
            "tanglish": ("ta", "en", "tanglish"),
        }
    )
    # Concept -> language -> tuple of normalized cue phrases/stems.
    concepts: dict[str, dict[str, tuple[str, ...]]] = Field(default_factory=dict)

    @field_validator("supported_languages")
    @classmethod
    def _normalize_languages(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(sorted({lang.strip().lower() for lang in value if lang.strip()}))

    @field_validator("language_families")
    @classmethod
    def _normalize_language_families(
        cls, value: dict[str, tuple[str, ...]]
    ) -> dict[str, tuple[str, ...]]:
        return {
            key.strip().lower(): tuple(
                sorted({item.strip().lower() for item in langs if item.strip()})
            )
            for key, langs in value.items()
            if key.strip()
        }

    @model_validator(mode="after")
    def _validate_bounds(self) -> RulesetConfig:
        if self.account_number_max_digits < self.account_number_min_digits:
            raise ValueError(
                "account_number_max_digits must be >= account_number_min_digits"
            )
        return self

    def is_rule_enabled(self, rule_id: str) -> bool:
        setting = self.rules.get(rule_id)
        return bool(setting and setting.enabled)

    def get_severity(self, rule_id: str) -> Severity:
        setting = self.rules.get(rule_id)
        return setting.severity if setting else Severity.MEDIUM

    @staticmethod
    def normalize_lang_tag(lang: str) -> str:
        """Normalize regional tags (e.g. 'en-IN', 'ta_IN') to base language."""
        cleaned = lang.strip().lower().replace("_", "-")
        if not cleaned:
            return "unknown"
        return cleaned.split("-", 1)[0]

    def is_supported_language(self, lang: str) -> bool:
        cleaned = lang.strip().lower().replace("_", "-")
        supported = set(self.supported_languages)
        return cleaned in supported or self.normalize_lang_tag(cleaned) in supported

    def languages_for(self, lang: str) -> set[str]:
        cleaned = lang.strip().lower().replace("_", "-")
        if not cleaned:
            return {"unknown"}
        base = self.normalize_lang_tag(cleaned)
        family = self.language_families.get(cleaned) or self.language_families.get(base)
        return set(family) if family else {base}

    def languages_compatible(self, lang_a: str, lang_b: str) -> bool:
        """Return True when two language tags share at least one base language."""
        return bool(self.languages_for(lang_a) & self.languages_for(lang_b))


def load_ruleset(path: str | Path) -> RulesetConfig:
    """Load and validate a versioned JSON ruleset from disk."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return RulesetConfig.model_validate(raw)
