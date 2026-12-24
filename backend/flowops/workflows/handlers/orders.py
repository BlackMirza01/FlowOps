"""W5 — order webhook → payment → stock → ship → invoice → email; retries → DLQ."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from flowops.config import get_settings
from flowops.models import AccountingEntry, DeadLetter, Product, RunLog, ShopOrder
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

    external_id = str(payload.get("order_id") or payload.get("external_id") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    sku = (payload.get("sku") or "").strip()
    qty = int(payload.get("qty") or 1)
    amount = float(payload.get("amount") or 0)
    payment_ok = payload.get("payment_ok")
    force_fail = payload.get("force_fail")  # optional step name to fail for demos/tests

    if not external_id or not email or not sku:
        return {
            "status": "failed",
            "error": "order_id, email, and sku are required",
            "steps": [_step("webhook", ok=False)],
            "output": {},
        }
    steps.append(_step("webhook", {"order_id": external_id, "sku": sku, "qty": qty}))

    existing = db.scalar(select(ShopOrder).where(ShopOrder.external_id == external_id))
    if existing and existing.fulfillment in {"shipped", "invoiced"}:
        steps.append(_step("idempotent", {"existing_id": existing.id}))
        return {
            "status": "success",
            "steps": steps,
            "output": {"order_id": existing.id, "fulfillment": existing.fulfillment, "idempotent": True},
        }

    order = existing or ShopOrder(
        external_id=external_id,
        email=email,
        sku=sku,
        qty=qty,
        amount=amount or 0.0,
    )
    if existing is None:
        db.add(order)
        db.flush()

    # --- payment check ---
    if force_fail == "payment" or payment_ok is False:
        order.payment_status = "failed"
        order.retries += 1
        steps.append(_step("payment", {"ok": False, "retries": order.retries}, ok=False))
        return _maybe_dead_letter(db, order, steps, settings.order_max_retries, "payment failed", run.id)

    order.payment_status = "paid"
    if amount:
        order.amount = amount
    steps.append(_step("payment", {"ok": True}))

    # --- stock reserve ---
    product = db.scalar(select(Product).where(Product.sku == sku))
    if product is None or force_fail == "stock":
        order.retries += 1
        steps.append(_step("stock_reserve", {"sku": sku, "found": product is not None}, ok=False))
        return _maybe_dead_letter(db, order, steps, settings.order_max_retries, f"no stock for {sku}", run.id)
    if product.stock < qty:
        order.retries += 1
        steps.append(_step("stock_reserve", {"sku": sku, "stock": product.stock, "need": qty}, ok=False))
        return _maybe_dead_letter(
            db, order, steps, settings.order_max_retries, f"insufficient stock for {sku}", run.id
        )

    product.stock -= qty
    order.fulfillment = "reserved"
    steps.append(_step("stock_reserve", {"sku": sku, "remaining": product.stock}))

    # --- shipment ---
    if force_fail == "shipment":
        order.retries += 1
        # roll back reservation on hard ship fail for the demo
        product.stock += qty
        order.fulfillment = "new"
        steps.append(_step("shipment", ok=False))
        return _maybe_dead_letter(db, order, steps, settings.order_max_retries, "shipment failed", run.id)

    tracking = f"TRK-{uuid4().hex[:10].upper()}"
    order.tracking = tracking
    order.fulfillment = "shipped"
    steps.append(_step("shipment", {"tracking": tracking}))

    # --- invoice + email ---
    entry = AccountingEntry(
        ref=f"AR-{external_id}",
        amount=order.amount,
        entry_type="ar_invoice",
        meta={"order_id": order.id, "sku": sku, "tracking": tracking},
    )
    db.add(entry)
    order.fulfillment = "invoiced"
    path = write_email(
        to=email,
        subject=f"Order {external_id} shipped",
        body=f"Your order is on the way. Tracking: {tracking}. Amount: {order.amount:.2f}.",
        meta={"order_id": order.id, "tracking": tracking},
    )
    steps.append(_step("invoice_email", {"accounting_ref": entry.ref, "email_file": path.name}))
    db.flush()

    return {
        "status": "success",
        "steps": steps,
        "output": {
            "order_id": order.id,
            "tracking": tracking,
            "accounting_ref": entry.ref,
            "fulfillment": order.fulfillment,
        },
    }


def _maybe_dead_letter(
    db: Session,
    order: ShopOrder,
    steps: list[dict[str, Any]],
    max_retries: int,
    reason: str,
    run_log_id: int,
) -> dict[str, Any]:
    if order.retries >= max_retries:
        order.fulfillment = "dead_letter"
        dl = DeadLetter(
            workflow_id="w5_orders",
            reason=reason,
            payload={"external_id": order.external_id, "retries": order.retries},
            run_log_id=run_log_id,
        )
        db.add(dl)
        db.flush()
        steps.append(_step("dead_letter", {"reason": reason, "retries": order.retries}, ok=False))
        return {
            "status": "failed",
            "error": f"dead-letter: {reason}",
            "steps": steps,
            "output": {"order_id": order.id, "dead_letter": True},
        }
    db.flush()
    return {
        "status": "failed",
        "error": reason,
        "steps": steps,
        "output": {"order_id": order.id, "retries": order.retries, "will_retry": True},
    }
