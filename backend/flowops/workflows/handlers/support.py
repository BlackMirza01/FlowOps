"""W4 — classify ticket → FAQ draft or human queue; SLA escalate after 4h."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from flowops.config import get_settings
from flowops.models import RunLog, Ticket
from flowops.services import llm
from flowops.services.outbox import write_email


def _step(name: str, detail: dict[str, Any] | None = None, ok: bool = True) -> dict[str, Any]:
    return {"step": name, "ok": ok, "detail": detail or {}}


def run(
    db: Session,
    payload: dict[str, Any],
    *,
    definition: dict[str, Any],
    run: RunLog,
) -> dict[str, Any]:
    settings = get_settings()
    steps: list[dict[str, Any]] = []
    mode = payload.get("mode") or "intake"  # intake | escalate

    if mode == "escalate":
        return _escalate(db, payload, steps, settings.support_sla_hours)

    subject = (payload.get("subject") or "").strip()
    body = (payload.get("body") or "").strip()
    if not subject:
        return {
            "status": "failed",
            "error": "subject is required",
            "steps": [_step("intake", ok=False)],
            "output": {},
        }

    ticket = Ticket(subject=subject, body=body, status="open")
    db.add(ticket)
    db.flush()
    steps.append(_step("intake", {"ticket_id": ticket.id}))

    classification = llm.classify_support_ticket(subject, body)
    ticket.category = classification["category"]
    ticket.confidence = classification["confidence"]
    steps.append(_step("classify", classification))

    if ticket.confidence >= settings.faq_confidence_gate:
        ticket.draft_reply = llm.draft_faq_reply(ticket.category)
        ticket.status = "auto_draft"
        steps.append(
            _step(
                "route",
                {"path": "auto_draft", "confidence": ticket.confidence, "gate": settings.faq_confidence_gate},
            )
        )
    else:
        ticket.status = "human_queue"
        steps.append(
            _step(
                "route",
                {"path": "human_queue", "confidence": ticket.confidence, "gate": settings.faq_confidence_gate},
            )
        )

    db.flush()
    return {
        "status": "success",
        "steps": steps,
        "output": {
            "ticket_id": ticket.id,
            "status": ticket.status,
            "category": ticket.category,
            "confidence": ticket.confidence,
            "draft_reply": ticket.draft_reply,
        },
    }


def _escalate(
    db: Session,
    payload: dict[str, Any],
    steps: list[dict[str, Any]],
    sla_hours: float,
) -> dict[str, Any]:
    """Simulate SLA clock: tickets older than sla_hours in human_queue escalate."""
    now = datetime.utcnow()
    # Tests can pass simulate_hours / ticket_id to force the clock.
    simulate_hours = payload.get("simulate_hours")
    ticket_id = payload.get("ticket_id")

    q = select(Ticket).where(Ticket.status == "human_queue")
    if ticket_id:
        q = q.where(Ticket.id == int(ticket_id))
    tickets = list(db.scalars(q))
    escalated: list[int] = []

    for ticket in tickets:
        age_hours = simulate_hours
        if age_hours is None:
            age_hours = (now - ticket.created_at).total_seconds() / 3600.0
        if age_hours >= sla_hours:
            ticket.status = "escalated"
            ticket.escalated_at = now
            write_email(
                to="ops@bottega.local",
                subject=f"SLA breach: ticket #{ticket.id}",
                body=f"Ticket '{ticket.subject}' sat in human_queue for ~{age_hours:.1f}h (SLA {sla_hours}h).",
                meta={"ticket_id": ticket.id},
            )
            escalated.append(ticket.id)

    db.flush()
    steps.append(_step("sla_scan", {"checked": len(tickets), "escalated": escalated, "sla_hours": sla_hours}))
    return {
        "status": "success",
        "steps": steps,
        "output": {"escalated": escalated},
    }
