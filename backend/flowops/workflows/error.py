"""E1 — failed runs land in run_log and write an alert file."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from flowops.config import ALERTS_DIR, get_settings
from flowops.services.outbox import write_email


def record_failure(
    *,
    workflow_id: str,
    run_log_id: int | None,
    error: str,
    payload: dict[str, Any] | None = None,
) -> Path:
    get_settings()
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
    path = ALERTS_DIR / f"alert_{stamp}_{uuid4().hex[:6]}.json"
    body = {
        "kind": "workflow_failure",
        "workflow_id": workflow_id,
        "run_log_id": run_log_id,
        "error": error,
        "payload": payload or {},
        "at": datetime.utcnow().isoformat() + "Z",
    }
    path.write_text(json.dumps(body, indent=2), encoding="utf-8")
    write_email(
        to="ops@bottega.local",
        subject=f"[FlowOps] Failed run: {workflow_id}",
        body=f"Workflow {workflow_id} failed.\nRun #{run_log_id}\n\n{error}",
        meta={"alert_file": str(path.name), "run_log_id": run_log_id},
    )
    return path
