"""W2 — lead webhook → dedupe → score → CRM upsert → round-robin → alert."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from flowops.config import get_settings
from flowops.models import Contact, LeadOwner, RunLog
from flowops.services import llm
from flowops.services.outbox import write_email


def _step(name: str, detail: dict[str, Any] | None = None, ok: bool = True) -> dict[str, Any]:
    return {"step": name, "ok": ok, "detail": detail or {}}


def _pick_owner(db: Session) -> LeadOwner | None:
    owners = list(db.scalars(select(LeadOwner).where(LeadOwner.active.is_(True)).order_by(LeadOwner.id)))
    if not owners:
        return None
    # Round-robin: least recently assigned, then lowest id.
    owners.sort(key=lambda o: (o.last_assigned_at or datetime.min, o.id))
    chosen = owners[0]
    chosen.last_assigned_at = datetime.utcnow()
    return chosen


def run(
    db: Session,
    payload: dict[str, Any],
    *,
    definition: dict[str, Any],
    run: RunLog,
) -> dict[str, Any]:
    settings = get_settings()
    steps: list[dict[str, Any]] = []

    email = (payload.get("email") or "").strip().lower()
    if not email or "@" not in email:
        return {
            "status": "failed",
            "error": "email is required",
            "steps": [_step("webhook", {"email": email}, ok=False)],
            "output": {},
        }
    steps.append(_step("webhook", {"email": email}))

    name = payload.get("name") or ""
    company = payload.get("company") or ""
    source = payload.get("source") or "webhook"

    existing = db.scalar(select(Contact).where(Contact.email == email))
    created = existing is None
    steps.append(_step("dedupe", {"exists": not created, "contact_id": existing.id if existing else None}))

    score = llm.score_lead(email, company=company, source=source)
    steps.append(_step("score", {"score": score}))

    owner = _pick_owner(db)
    if existing:
        existing.name = name or existing.name
        existing.company = company or existing.company
        existing.score = score
        existing.source = source
        existing.updated_at = datetime.utcnow()
        if owner and existing.owner_id is None:
            existing.owner_id = owner.id
        contact = existing
        action = "updated"
    else:
        contact = Contact(
            email=email,
            name=name,
            company=company,
            score=score,
            source=source,
            owner_id=owner.id if owner else None,
            consented=bool(payload.get("consented", True)),
        )
        db.add(contact)
        action = "created"
    db.flush()
    steps.append(
        _step(
            "crm_upsert",
            {"action": action, "contact_id": contact.id, "owner_id": contact.owner_id},
        )
    )
    steps.append(
        _step(
            "round_robin",
            {"owner_id": owner.id if owner else None, "owner_email": owner.email if owner else None},
        )
    )

    alerted = False
    if score >= settings.lead_alert_score and owner:
        write_email(
            to=owner.email,
            subject=f"Hot lead ({score}): {email}",
            body=f"{name or email} from {company or 'n/a'} scored {score}. Source={source}.",
            meta={"contact_id": contact.id, "score": score},
        )
        alerted = True
    steps.append(_step("alert", {"sent": alerted, "threshold": settings.lead_alert_score}))

    return {
        "status": "success",
        "steps": steps,
        "output": {
            "contact_id": contact.id,
            "score": score,
            "created": created,
            "alerted": alerted,
            "owner_id": contact.owner_id,
        },
    }
