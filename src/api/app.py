"""FastAPI ingestion and verdict-lookup service."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import JSONResponse

from src.jobqueue.memory_queue import InMemoryCallQueue
from src.jobqueue.worker_pool import AuditWorkerPool
from src.models.call import CallTranscript
from src.models.ruleset import load_ruleset
from src.models.verdict import AuditVerdict

_DEFAULT_RULESET = Path(__file__).resolve().parents[1] / "rules" / "ruleset_v1.json"
_DEFAULT_DB = Path("data") / "audit.db"


def create_app(
    db_path: str | Path | None = None,
    ruleset_path: str | Path | None = None,
    num_workers: int = 2,
    disabled_rules: tuple[str, ...] = (),
) -> FastAPI:
    """Build a configured FastAPI application managing queue, workers, and SQLite."""
    resolved_db = Path(db_path or os.getenv("AUDIT_DB_PATH", str(_DEFAULT_DB)))
    resolved_ruleset = Path(
        ruleset_path or os.getenv("AUDIT_RULESET_PATH", str(_DEFAULT_RULESET))
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        from src.storage.sqlite_store import SQLiteAuditStore

        ruleset = load_ruleset(resolved_ruleset)
        store = SQLiteAuditStore(resolved_db)
        queue = InMemoryCallQueue()
        pool = AuditWorkerPool(
            queue=queue,
            store=store,
            ruleset=ruleset,
            num_workers=num_workers,
            disabled_rules=disabled_rules,
        )
        app.state.store = store
        app.state.queue = queue
        app.state.pool = pool
        app.state.ruleset = ruleset
        await pool.start()
        try:
            yield
        finally:
            await pool.stop()
            store.close()

    app = FastAPI(
        title="Multilingual Voice-Agent Compliance Auditor",
        version="1.0.0",
        lifespan=lifespan,
    )

    @app.post("/calls", status_code=status.HTTP_202_ACCEPTED)
    async def submit_call(call: CallTranscript) -> dict[str, object]:
        store = app.state.store
        queue = app.state.queue
        current_status, newly_inserted = store.ingest_call(call)
        if newly_inserted:
            await queue.enqueue(call.call_id)
        return {
            "call_id": call.call_id,
            "status": current_status,
            "duplicate": not newly_inserted,
        }

    @app.get("/verdicts/{call_id}", response_model=AuditVerdict)
    async def get_verdict(call_id: str) -> AuditVerdict | JSONResponse:
        store = app.state.store
        verdict = store.get_verdict(call_id)
        if verdict is not None:
            return verdict

        dead_letter = store.get_dead_letter(call_id)
        if dead_letter is not None:
            return JSONResponse(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                content={
                    "detail": "call_dead_lettered",
                    "dead_letter": dead_letter.model_dump(),
                },
            )

        call_status = store.get_call_status(call_id)
        if call_status is not None:
            return JSONResponse(
                status_code=status.HTTP_202_ACCEPTED,
                content={"call_id": call_id, "status": call_status},
            )

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"call_id {call_id!r} not found",
        )

    @app.get("/health")
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "ruleset_version": app.state.ruleset.ruleset_version,
            "queue_size": app.state.queue.qsize(),
            "counts": app.state.store.counts(),
        }

    return app


app = create_app()
