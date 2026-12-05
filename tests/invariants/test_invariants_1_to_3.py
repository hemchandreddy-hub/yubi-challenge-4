"""Invariants I1-I3 (reserved for the author to write)."""

from __future__ import annotations


def test_i1_no_drops() -> None:
    """I1: Every ingested call ends with exactly one verdict or one dead-letter record."""
    raise NotImplementedError("I1 test is reserved for the author to write.")


def test_i2_no_double_processing() -> None:
    """I2: Duplicate submissions / retries never create two verdicts for one call_id."""
    raise NotImplementedError("I2 test is reserved for the author to write.")


def test_i3_determinism() -> None:
    """I3: Same call + same ruleset_version always produces the identical AuditVerdict."""
    raise NotImplementedError("I3 test is reserved for the author to write.")
