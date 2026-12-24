"""Load workflow JSON defs and execute the matching Python handler."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from flowops.config import WORKFLOWS_DIR, get_settings
from flowops.models import RunLog
from flowops.workflows.error import record_failure
from flowops.workflows.handlers import HANDLERS


def list_definitions() -> list[dict[str, Any]]:
    get_settings()
    defs: list[dict[str, Any]] = []
    for path in sorted(WORKFLOWS_DIR.glob("*.json")):
        defs.append(json.loads(path.read_text(encoding="utf-8")))
    return defs


def load_definition(workflow_id: str) -> dict[str, Any]:
    get_settings()
    # Prefer exact filename match, then id field scan.
    direct = WORKFLOWS_DIR / f"{workflow_id}.json"
    if direct.exists():
        return json.loads(direct.read_text(encoding="utf-8"))
    for path in WORKFLOWS_DIR.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("id") == workflow_id:
            return data
    raise KeyError(f"Unknown workflow: {workflow_id}")


def run_workflow(
    db: Session,
    workflow_id: str,
    payload: dict[str, Any] | None = None,
    *,
    trigger: str = "manual",
) -> RunLog:
    definition = load_definition(workflow_id)
    handler_name = definition["handler"]
    handler = HANDLERS.get(handler_name)
    if handler is None:
        raise KeyError(f"No handler registered for {handler_name}")

    run = RunLog(
        workflow_id=definition["id"],
        workflow_version=definition.get("version", "1.0.0"),
        status="running",
        trigger=trigger,
        input_payload=payload or {},
        steps=[],
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    try:
        result = handler(db, payload or {}, definition=definition, run=run)
        run.steps = result.get("steps", [])
        run.output_payload = result.get("output", {})
        run.status = result.get("status", "success")
        run.finished_at = datetime.utcnow()
        if run.status == "failed":
            run.error_message = result.get("error", "handler reported failure")
            record_failure(
                workflow_id=run.workflow_id,
                run_log_id=run.id,
                error=run.error_message or "failed",
                payload=payload or {},
            )
        db.commit()
        db.refresh(run)
        return run
    except Exception as exc:  # noqa: BLE001 — surface any handler crash into E1
        run.status = "failed"
        run.error_message = str(exc)
        run.finished_at = datetime.utcnow()
        db.commit()
        db.refresh(run)
        record_failure(
            workflow_id=run.workflow_id,
            run_log_id=run.id,
            error=str(exc),
            payload=payload or {},
        )
        return run
