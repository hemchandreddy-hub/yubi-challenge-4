"""Input data models for call transcripts and ASR segments."""

from __future__ import annotations

import math
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Speaker(str, Enum):
    """Permitted speaker roles in an audited call transcript."""

    AGENT = "agent"
    BORROWER = "borrower"
    THIRD_PARTY = "third_party"
    UNKNOWN = "unknown"


class Segment(BaseModel):
    """Single ASR-transcribed utterance within a call.

    Frozen to prevent rules from mutating shared call state across evaluations.
    """

    model_config = ConfigDict(frozen=True)

    speaker: Speaker
    lang: str = Field(default="unknown")
    text: str = Field(default="")
    # None represents missing ASR confidence; downstream engine routes critical
    # segments with missing confidence to NEEDS_REVIEW (Invariant I6).
    asr_confidence: float | None = Field(default=None)
    start_ms: int = Field(..., ge=0)
    end_ms: int = Field(..., ge=0)

    @field_validator("lang", mode="before")
    @classmethod
    def _normalize_lang(cls, value: object) -> str:
        # Normalize blank or whitespace-only language tags to "unknown" rather
        # than dropping the call at validation time.
        if value is None:
            return "unknown"
        normalized = str(value).strip().lower()
        return normalized or "unknown"

    @field_validator("asr_confidence")
    @classmethod
    def _validate_confidence(cls, value: float | None) -> float | None:
        if value is None:
            return None
        if math.isnan(value) or math.isinf(value) or not (0.0 <= value <= 1.0):
            raise ValueError("asr_confidence must be finite and between 0.0 and 1.0")
        return value

    @model_validator(mode="after")
    def _validate_timestamps(self) -> Segment:
        if self.end_ms < self.start_ms:
            raise ValueError("end_ms must be greater than or equal to start_ms")
        return self


class CallTranscript(BaseModel):
    """Complete input transcript for a single voice-agent call."""

    model_config = ConfigDict(frozen=True)

    call_id: str = Field(..., min_length=1)
    # Use a tuple rather than a list so frozen=True enforces true immutability
    # across multiprocessing and concurrent rule evaluation.
    segments: tuple[Segment, ...] = Field(default=())

    @field_validator("call_id")
    @classmethod
    def _validate_call_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("call_id must not be blank")
        return cleaned
