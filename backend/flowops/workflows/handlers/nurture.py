"""W3 — daily nurture step for consented contacts; unsubscribe stops sends."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from flowops.models import Contact, RunLog
from flowops.services.outbox import write_email

NURTURE_COPY = {
    1: ("Welcome to Bottega", "Thanks for joining — here's a quick intro to our catalog."),
    2: ("Tips from the floor", "Three ways teams use Bottega day to day."),
    3: ("Case study", "How a mid-size shop cut invoice time by half."),
    4: ("Ready when you are", "Book a walkthrough if you want a live look."),
}


def _step(name: str, detail: dict[str, Any] | None = None, ok: bool = True) -> dict[str, Any]:
    return {"step": name, "ok": ok, "detail": detail or {}}


def unsubscribe(db: Session, email: str) -> Contact | None:
    contact = db.scalar(select(Contact).where(Contact.email == email.strip().lower()))
    if contact is None:
        return None
    contact.unsubscribed = True
    contact.consented = False
    contact.updated_at = datetime.utcnow()
    db.flush()
    return contact


def run(
    db: Session,
    payload: dict[str, Any],
    *,
    definition: dict[str, Any],
    run: RunLog,
) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    # Optional single-contact override for tests; otherwise batch all eligible.
    email_filter = (payload.get("email") or "").strip().lower() or None

    q = select(Contact).where(Contact.consented.is_(True), Contact.unsubscribed.is_(False))
    if email_filter:
        q = q.where(Contact.email == email_filter)
    contacts = list(db.scalars(q))
    steps.append(_step("select", {"count": len(contacts)}))

    sent: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for contact in contacts:
        if contact.unsubscribed or not contact.consented:
            skipped.append({"email": contact.email, "reason": "unsubscribed"})
            continue
        next_step = contact.nurture_step + 1
        if next_step not in NURTURE_COPY:
            skipped.append({"email": contact.email, "reason": "sequence_complete"})
            continue
        subject, body = NURTURE_COPY[next_step]
        path = write_email(
            to=contact.email,
            subject=subject,
            body=body,
            meta={"nurture_step": next_step, "contact_id": contact.id},
        )
        contact.nurture_step = next_step
        contact.last_nurture_at = datetime.utcnow()
        sent.append({"email": contact.email, "step": next_step, "file": path.name})

    db.flush()
    steps.append(_step("send", {"sent": len(sent), "skipped": len(skipped)}))

    return {
        "status": "success",
        "steps": steps,
        "output": {"sent": sent, "skipped": skipped},
    }
