"""W6 — sync KPI snapshot + email digest."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from flowops.models import Contact, Invoice, KpiSnapshot, RunLog, ShopOrder, Ticket
from flowops.services.outbox import write_email


def _step(name: str, detail: dict[str, Any] | None = None, ok: bool = True) -> dict[str, Any]:
    return {"step": name, "ok": ok, "detail": detail or {}}


def collect_kpis(db: Session) -> dict[str, Any]:
    invoices_posted = db.scalar(select(func.count()).select_from(Invoice).where(Invoice.status == "posted")) or 0
    invoices_pending = (
        db.scalar(select(func.count()).select_from(Invoice).where(Invoice.status == "pending_approval")) or 0
    )
    leads = db.scalar(select(func.count()).select_from(Contact)) or 0
    hot_leads = db.scalar(select(func.count()).select_from(Contact).where(Contact.score >= 70)) or 0
    open_tickets = (
        db.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.status.in_(["open", "human_queue", "auto_draft", "escalated"]))
        )
        or 0
    )
    orders_shipped = (
        db.scalar(
            select(func.count()).select_from(ShopOrder).where(ShopOrder.fulfillment.in_(["shipped", "invoiced"]))
        )
        or 0
    )
    revenue = db.scalar(
        select(func.coalesce(func.sum(ShopOrder.amount), 0.0)).where(
            ShopOrder.fulfillment.in_(["shipped", "invoiced"])
        )
    )
    return {
        "invoices_posted": invoices_posted,
        "invoices_pending_approval": invoices_pending,
        "contacts": leads,
        "hot_leads": hot_leads,
        "open_tickets": open_tickets,
        "orders_fulfilled": orders_shipped,
        "revenue": float(revenue or 0),
        "captured_at": datetime.utcnow().isoformat() + "Z",
    }


def run(
    db: Session,
    payload: dict[str, Any],
    *,
    definition: dict[str, Any],
    run: RunLog,
) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    metrics = collect_kpis(db)
    snap = KpiSnapshot(metrics=metrics)
    db.add(snap)
    db.flush()
    steps.append(_step("sync_kpis", {"snapshot_id": snap.id, **{k: metrics[k] for k in metrics if k != "captured_at"}}))

    to = payload.get("to") or "ops@bottega.local"
    lines = [
        "FlowOps daily digest",
        f"- Invoices posted: {metrics['invoices_posted']}",
        f"- Awaiting approval: {metrics['invoices_pending_approval']}",
        f"- Contacts: {metrics['contacts']} (hot: {metrics['hot_leads']})",
        f"- Open tickets: {metrics['open_tickets']}",
        f"- Orders fulfilled: {metrics['orders_fulfilled']}",
        f"- Revenue: {metrics['revenue']:.2f}",
    ]
    path = write_email(
        to=to,
        subject="FlowOps KPI digest",
        body="\n".join(lines),
        meta={"snapshot_id": snap.id},
    )
    steps.append(_step("email_digest", {"to": to, "file": path.name}))

    return {
        "status": "success",
        "steps": steps,
        "output": {"snapshot_id": snap.id, "metrics": metrics, "email_file": path.name},
    }
