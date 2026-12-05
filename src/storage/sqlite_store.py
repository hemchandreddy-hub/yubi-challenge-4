"""Single-writer SQLite WAL store for durable calls, verdicts, and dead letters."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from src.models.call import CallTranscript
from src.models.verdict import AuditVerdict, DeadLetterRecord

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS calls (
    call_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS verdicts (
    call_id TEXT PRIMARY KEY,
    verdict TEXT NOT NULL,
    payload TEXT NOT NULL,
    ruleset_version TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS dead_letters (
    call_id TEXT PRIMARY KEY,
    error TEXT NOT NULL,
    raw_payload TEXT NOT NULL,
    attempts INTEGER NOT NULL,
    created_at REAL NOT NULL
);
"""


class SQLiteAuditStore:
    """Thread-safe single-writer SQLite persistence enforcing I1, I2, and I8."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # Single coordinator/API process owns writes; WAL allows concurrent reads.
        self._conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.execute("PRAGMA busy_timeout=5000;")
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def ingest_call(self, call: CallTranscript) -> tuple[str, bool]:
        """Persist call idempotently before queuing; returns (status, newly_inserted)."""
        now = time.time()
        payload = call.model_dump_json()
        with self._conn:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO calls (call_id, payload, status, attempts, updated_at)
                VALUES (?, ?, 'PENDING', 0, ?)
                """,
                (call.call_id, payload, now),
            )
            if cur.rowcount == 1:
                return ("PENDING", True)
            row = self._conn.execute(
                "SELECT status FROM calls WHERE call_id = ?", (call.call_id,)
            ).fetchone()
            return (str(row[0]) if row else "PENDING", False)

    def claim_for_processing(self, call_id: str) -> tuple[CallTranscript, int] | None:
        """Mark PENDING/IN_PROGRESS call as IN_PROGRESS and return (call, attempts)."""
        now = time.time()
        with self._conn:
            row = self._conn.execute(
                "SELECT payload, status, attempts FROM calls WHERE call_id = ?",
                (call_id,),
            ).fetchone()
            if row is None or row[1] in ("DONE", "DEAD_LETTER"):
                return None
            new_attempts = int(row[2]) + 1
            self._conn.execute(
                "UPDATE calls SET status = 'IN_PROGRESS', attempts = ?, updated_at = ? "
                "WHERE call_id = ?",
                (new_attempts, now, call_id),
            )
        return (CallTranscript.model_validate_json(row[0]), new_attempts)

    def requeue_for_retry(self, call_id: str, reset_attempt: bool = False) -> bool:
        """Reset unfinished call to PENDING unless already DONE or DEAD_LETTER."""
        now = time.time()
        with self._conn:
            if reset_attempt:
                cur = self._conn.execute(
                    "UPDATE calls SET status = 'PENDING', attempts = MAX(0, attempts - 1), "
                    "updated_at = ? WHERE call_id = ? AND status NOT IN ('DONE', 'DEAD_LETTER')",
                    (now, call_id),
                )
            else:
                cur = self._conn.execute(
                    "UPDATE calls SET status = 'PENDING', updated_at = ? "
                    "WHERE call_id = ? AND status NOT IN ('DONE', 'DEAD_LETTER')",
                    (now, call_id),
                )
            return cur.rowcount == 1

    def save_verdict(self, verdict: AuditVerdict) -> bool:
        """Atomically store verdict once (idempotent by call_id) and mark call DONE."""
        now = time.time()
        payload = verdict.model_dump_json()
        with self._conn:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO verdicts (call_id, verdict, payload, ruleset_version, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    verdict.call_id,
                    verdict.verdict.value,
                    payload,
                    verdict.ruleset_version,
                    now,
                ),
            )
            self._conn.execute(
                "UPDATE calls SET status = 'DONE', updated_at = ? WHERE call_id = ?",
                (now, verdict.call_id),
            )
            return cur.rowcount == 1

    def save_dead_letter(self, record: DeadLetterRecord) -> bool:
        """Atomically record terminal failure and mark call DEAD_LETTER."""
        now = time.time()
        with self._conn:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO dead_letters (call_id, error, raw_payload, attempts, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (record.call_id, record.error, record.raw_payload, record.attempts, now),
            )
            self._conn.execute(
                "UPDATE calls SET status = 'DEAD_LETTER', updated_at = ? WHERE call_id = ?",
                (now, record.call_id),
            )
            return cur.rowcount == 1

    def pending_call_ids(self) -> list[str]:
        """Return unfinished call_ids (PENDING or IN_PROGRESS) for crash recovery."""
        rows = self._conn.execute(
            "SELECT call_id FROM calls WHERE status IN ('PENDING', 'IN_PROGRESS') "
            "ORDER BY updated_at ASC, call_id ASC"
        ).fetchall()
        return [str(r[0]) for r in rows]

    def get_call_status(self, call_id: str) -> str | None:
        row = self._conn.execute(
            "SELECT status FROM calls WHERE call_id = ?", (call_id,)
        ).fetchone()
        return str(row[0]) if row else None

    def get_verdict(self, call_id: str) -> AuditVerdict | None:
        row = self._conn.execute(
            "SELECT payload FROM verdicts WHERE call_id = ?", (call_id,)
        ).fetchone()
        return AuditVerdict.model_validate_json(row[0]) if row else None

    def get_dead_letter(self, call_id: str) -> DeadLetterRecord | None:
        row = self._conn.execute(
            "SELECT call_id, error, raw_payload, attempts FROM dead_letters WHERE call_id = ?",
            (call_id,),
        ).fetchone()
        if row is None:
            return None
        return DeadLetterRecord(
            call_id=row[0], error=row[1], raw_payload=row[2], attempts=int(row[3])
        )

    def counts(self) -> dict[str, int]:
        calls_total = self._conn.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
        verdicts_total = self._conn.execute("SELECT COUNT(*) FROM verdicts").fetchone()[0]
        dlq_total = self._conn.execute("SELECT COUNT(*) FROM dead_letters").fetchone()[0]
        pending_total = self._conn.execute(
            "SELECT COUNT(*) FROM calls WHERE status IN ('PENDING', 'IN_PROGRESS')"
        ).fetchone()[0]
        return {
            "calls": int(calls_total),
            "verdicts": int(verdicts_total),
            "dead_letters": int(dlq_total),
            "pending": int(pending_total),
        }
