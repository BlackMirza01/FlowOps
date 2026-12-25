"""D1 — ops dashboard: last runs, approve invoices, KPI cards."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from flowops.auth import get_current_user, require_roles
from flowops.database import get_db
from flowops.models import DeadLetter, Invoice, KpiSnapshot, RunLog, User
from flowops.workflows.handlers import invoice as invoice_handler
from flowops.workflows.handlers.reporting import collect_kpis

router = APIRouter(prefix="/ops", tags=["ops"])


class ApproveIn(BaseModel):
    approve: bool = True


@router.get("/runs")
def last_runs(limit: int = 40, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.scalars(select(RunLog).order_by(RunLog.id.desc()).limit(min(limit, 200)))
    return [
        {
            "id": r.id,
            "workflow_id": r.workflow_id,
            "status": r.status,
            "trigger": r.trigger,
            "error_message": r.error_message,
            "started_at": r.started_at.isoformat() + "Z" if r.started_at else None,
            "finished_at": r.finished_at.isoformat() + "Z" if r.finished_at else None,
            "steps": r.steps,
            "output_payload": r.output_payload,
        }
        for r in rows
    ]


@router.get("/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    r = db.get(RunLog, run_id)
    if r is None:
        raise HTTPException(status_code=404, detail="run not found")
    return {
        "id": r.id,
        "workflow_id": r.workflow_id,
        "workflow_version": r.workflow_version,
        "status": r.status,
        "trigger": r.trigger,
        "input_payload": r.input_payload,
        "output_payload": r.output_payload,
        "steps": r.steps,
        "error_message": r.error_message,
        "started_at": r.started_at.isoformat() + "Z" if r.started_at else None,
        "finished_at": r.finished_at.isoformat() + "Z" if r.finished_at else None,
    }


@router.get("/kpis")
def kpis(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    live = collect_kpis(db)
    latest = db.scalar(select(KpiSnapshot).order_by(KpiSnapshot.id.desc()).limit(1))
    return {"live": live, "last_snapshot": latest.metrics if latest else None}


@router.get("/approvals")
def pending_approvals(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.scalars(
        select(Invoice).where(Invoice.status == "pending_approval").order_by(Invoice.id.desc())
    )
    return [
        {
            "id": i.id,
            "invoice_number": i.invoice_number,
            "amount": i.amount,
            "currency": i.currency,
            "vendor_id": i.vendor_id,
            "extracted": i.extracted,
            "run_log_id": i.run_log_id,
        }
        for i in rows
    ]


@router.post("/approvals/{invoice_id}")
def decide_approval(
    invoice_id: int,
    body: ApproveIn,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("approver")),
):
    try:
        inv = invoice_handler.approve_invoice(db, invoice_id, approve=body.approve)
        db.commit()
        db.refresh(inv)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "id": inv.id,
        "status": inv.status,
        "invoice_number": inv.invoice_number,
        "amount": inv.amount,
    }


@router.get("/dead-letters")
def dead_letters(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.scalars(select(DeadLetter).order_by(DeadLetter.id.desc()).limit(50))
    return [
        {
            "id": d.id,
            "workflow_id": d.workflow_id,
            "reason": d.reason,
            "payload": d.payload,
            "run_log_id": d.run_log_id,
            "created_at": d.created_at.isoformat() + "Z",
        }
        for d in rows
    ]


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> dict[str, Any]:
    live = collect_kpis(db)
    pending = list(
        db.scalars(select(Invoice).where(Invoice.status == "pending_approval").order_by(Invoice.id.desc()))
    )
    recent = list(db.scalars(select(RunLog).order_by(RunLog.id.desc()).limit(12)))
    return {
        "kpis": live,
        "pending_approvals": [
            {"id": i.id, "invoice_number": i.invoice_number, "amount": i.amount, "currency": i.currency}
            for i in pending
        ],
        "recent_runs": [
            {
                "id": r.id,
                "workflow_id": r.workflow_id,
                "status": r.status,
                "started_at": r.started_at.isoformat() + "Z" if r.started_at else None,
                "error_message": r.error_message,
            }
            for r in recent
        ],
    }
