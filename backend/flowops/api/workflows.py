from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from flowops.api.webhook_auth import verified_json
from flowops.auth import get_current_user
from flowops.database import get_db
from flowops.models import User
from flowops.workflows import runner
from flowops.workflows.handlers import nurture as nurture_handler

router = APIRouter(prefix="/workflows", tags=["workflows"])


class RunIn(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)
    trigger: str = "api"


class UnsubscribeIn(BaseModel):
    email: str = Field(min_length=3)


def _run_out(run) -> dict[str, Any]:
    return {
        "id": run.id,
        "workflow_id": run.workflow_id,
        "workflow_version": run.workflow_version,
        "status": run.status,
        "trigger": run.trigger,
        "input_payload": run.input_payload,
        "output_payload": run.output_payload,
        "steps": run.steps,
        "error_message": run.error_message,
        "started_at": run.started_at.isoformat() + "Z" if run.started_at else None,
        "finished_at": run.finished_at.isoformat() + "Z" if run.finished_at else None,
    }


@router.get("")
def list_workflows(_: User = Depends(get_current_user)):
    return runner.list_definitions()


@router.post("/{workflow_id}/run")
def run_one(
    workflow_id: str,
    body: RunIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    try:
        run = runner.run_workflow(db, workflow_id, body.payload, trigger=body.trigger)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _run_out(run)


@router.post("/webhooks/leads")
def webhook_leads(payload: dict[str, Any] = Depends(verified_json), db: Session = Depends(get_db)):
    run = runner.run_workflow(db, "w2_leads", payload, trigger="webhook")
    return _run_out(run)


@router.post("/webhooks/orders")
def webhook_orders(payload: dict[str, Any] = Depends(verified_json), db: Session = Depends(get_db)):
    # `force_fail` is a demo hook for authenticated manual runs; outside callers may not use it.
    payload.pop("force_fail", None)
    run = runner.run_workflow(db, "w5_orders", payload, trigger="webhook")
    return _run_out(run)


@router.post("/nurture/unsubscribe")
def unsubscribe(body: UnsubscribeIn, db: Session = Depends(get_db)):
    contact = nurture_handler.unsubscribe(db, body.email)
    db.commit()
    if contact is None:
        raise HTTPException(status_code=404, detail="contact not found")
    return {"email": contact.email, "unsubscribed": True, "consented": contact.consented}
