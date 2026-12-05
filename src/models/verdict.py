"""Output verdict, violation evidence, and dead-letter models."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class VerdictStatus(str, Enum):
    """Final compliance classification for an audited call."""

    COMPLIANT = "COMPLIANT"
    VIOLATION = "VIOLATION"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class Severity(str, Enum):
    """Policy severity level assigned to a rule violation."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class Violation(BaseModel):
    """Single policy breach backed by concrete segment indices (Invariant I5)."""

    model_config = ConfigDict(frozen=True)

    rule_id: str = Field(..., min_length=1)
    severity: Severity
    evidence_indices: tuple[int, ...] = Field(..., min_length=1)
    reason: str = Field(default="")

    @field_validator("evidence_indices")
    @classmethod
    def _normalize_indices(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if any(idx < 0 for idx in value):
            raise ValueError("evidence_indices must be non-negative")
        # Deduplicate and sort so rule output order never varies (Invariant I3).
        return tuple(sorted(set(value)))


class AuditVerdict(BaseModel):
    """Final compliance verdict emitted for a single call_id."""

    model_config = ConfigDict(frozen=True)

    call_id: str = Field(..., min_length=1)
    verdict: VerdictStatus
    violations: tuple[Violation, ...] = Field(default=())
    # Diagnostic indices of rule-critical segments below confidence threshold.
    uncertain_indices: tuple[int, ...] = Field(default=())
    # Non-empty only for call-level review triggers without segment indices (e.g. empty call).
    review_reason: str = Field(default="")
    ruleset_version: str = Field(..., min_length=1)

    @field_validator("uncertain_indices")
    @classmethod
    def _normalize_uncertain(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if any(idx < 0 for idx in value):
            raise ValueError("uncertain_indices must be non-negative")
        return tuple(sorted(set(value)))

    @model_validator(mode="after")
    def _validate_verdict_consistency(self) -> AuditVerdict:
        has_reason = bool(self.review_reason.strip())
        if self.verdict == VerdictStatus.COMPLIANT:
            if self.violations:
                raise ValueError("COMPLIANT verdict cannot contain violations")
            if self.uncertain_indices or has_reason:
                raise ValueError(
                    "COMPLIANT verdict cannot have uncertain_indices or review_reason (I6)"
                )
        elif self.verdict == VerdictStatus.VIOLATION:
            if not self.violations:
                raise ValueError("VIOLATION verdict must contain at least one violation")
        elif self.verdict == VerdictStatus.NEEDS_REVIEW:
            if self.violations:
                raise ValueError(
                    "NEEDS_REVIEW verdict cannot contain violations (VIOLATION outranks it)"
                )
            if not self.uncertain_indices and not has_reason:
                raise ValueError(
                    "NEEDS_REVIEW verdict requires uncertain_indices or review_reason"
                )
        return self


class DeadLetterRecord(BaseModel):
    """Terminal failure record stored when a call cannot be audited after retries."""

    model_config = ConfigDict(frozen=True)

    call_id: str = Field(..., min_length=1)
    error: str = Field(..., min_length=1)
    raw_payload: str
    attempts: int = Field(..., ge=1)
