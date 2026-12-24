"""W1 — invoice ingest → extract → validate → dup check → approval → accounting."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from flowops.config import get_settings
from flowops.models import AccountingEntry, Invoice, RunLog, Vendor
from flowops.services import llm, storage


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

    # --- ingest ---
    xml_text = payload.get("xml")
    pdf_meta = payload.get("pdf_meta")
    raw_bytes = payload.get("file_bytes")
    filename = payload.get("filename") or ("invoice.xml" if xml_text else "invoice.pdf")
    source_path = None
    if xml_text:
        source_path = storage.save_text(xml_text, filename=filename, folder="invoices")
    elif isinstance(raw_bytes, (bytes, bytearray)):
        source_path = storage.save_bytes(bytes(raw_bytes), filename=filename, folder="invoices")
    elif pdf_meta:
        # Keep a meta sidecar so the "object store" still has something.
        source_path = storage.save_text(
            str(pdf_meta), filename=filename.replace(".pdf", ".meta.txt"), folder="invoices"
        )
    steps.append(_step("ingest", {"path": str(source_path) if source_path else None}))

    # --- extract ---
    if xml_text:
        extracted = llm.extract_invoice_from_xml(xml_text)
    elif pdf_meta:
        extracted = llm.extract_invoice_from_pdf_meta(pdf_meta)
    else:
        return {
            "status": "failed",
            "error": "Need xml or pdf_meta to extract invoice fields",
            "steps": steps + [_step("extract", ok=False)],
            "output": {},
        }
    steps.append(_step("extract", extracted))

    # --- validate ---
    errors = []
    if not extracted["invoice_number"] or extracted["invoice_number"] == "UNKNOWN":
        errors.append("missing invoice_number")
    if extracted["amount"] <= 0:
        errors.append("amount must be > 0")
    if errors:
        return {
            "status": "failed",
            "error": "; ".join(errors),
            "steps": steps + [_step("validate", {"errors": errors}, ok=False)],
            "output": {"extracted": extracted},
        }
    steps.append(_step("validate", {"ok": True}))

    # --- vendor upsert ---
    vendor = db.scalar(select(Vendor).where(Vendor.name == extracted["vendor_name"]))
    if vendor is None:
        vendor = Vendor(name=extracted["vendor_name"], email="")
        db.add(vendor)
        db.flush()

    # --- dup check ---
    existing = db.scalar(
        select(Invoice).where(
            Invoice.invoice_number == extracted["invoice_number"],
            Invoice.vendor_id == vendor.id,
            Invoice.status.in_(["validated", "pending_approval", "approved", "posted"]),
        )
    )
    if existing:
        dup = Invoice(
            vendor_id=vendor.id,
            invoice_number=extracted["invoice_number"],
            amount=extracted["amount"],
            currency=extracted["currency"],
            status="duplicate",
            source_file=str(source_path) if source_path else None,
            extracted=extracted,
            run_log_id=run.id,
        )
        db.add(dup)
        db.flush()
        steps.append(_step("dup_check", {"duplicate": True, "existing_id": existing.id}, ok=False))
        return {
            "status": "failed",
            "error": f"Duplicate invoice {extracted['invoice_number']}",
            "steps": steps,
            "output": {"invoice_id": dup.id, "duplicate_of": existing.id},
        }
    steps.append(_step("dup_check", {"duplicate": False}))

    inv = Invoice(
        vendor_id=vendor.id,
        invoice_number=extracted["invoice_number"],
        amount=extracted["amount"],
        currency=extracted["currency"],
        status="validated",
        source_file=str(source_path) if source_path else None,
        extracted=extracted,
        run_log_id=run.id,
    )
    db.add(inv)
    db.flush()

    # --- approval gate ---
    if inv.amount > settings.invoice_approval_threshold:
        inv.status = "pending_approval"
        steps.append(
            _step(
                "approval",
                {"required": True, "threshold": settings.invoice_approval_threshold, "invoice_id": inv.id},
            )
        )
        db.flush()
        return {
            "status": "waiting_approval",
            "steps": steps,
            "output": {"invoice_id": inv.id, "amount": inv.amount},
        }

    inv.status = "approved"
    steps.append(_step("approval", {"required": False, "auto_approved": True}))

    # --- post to accounting ---
    entry = AccountingEntry(
        ref=f"AP-{inv.invoice_number}",
        amount=inv.amount,
        entry_type="ap_invoice",
        meta={"invoice_id": inv.id, "vendor_id": vendor.id},
    )
    db.add(entry)
    inv.status = "posted"
    inv.posted_at = datetime.utcnow()
    steps.append(_step("post_accounting", {"entry_ref": entry.ref}))
    db.flush()

    return {
        "status": "success",
        "steps": steps,
        "output": {"invoice_id": inv.id, "accounting_ref": entry.ref},
    }


def approve_invoice(db: Session, invoice_id: int, *, approve: bool = True) -> Invoice:
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise KeyError("invoice not found")
    if inv.status != "pending_approval":
        raise ValueError(f"invoice status is {inv.status}, expected pending_approval")
    if not approve:
        inv.status = "rejected"
        db.flush()
        return inv

    inv.status = "approved"
    entry = AccountingEntry(
        ref=f"AP-{inv.invoice_number}",
        amount=inv.amount,
        entry_type="ap_invoice",
        meta={"invoice_id": inv.id, "vendor_id": inv.vendor_id, "manual_approval": True},
    )
    db.add(entry)
    inv.status = "posted"
    inv.posted_at = datetime.utcnow()
    db.flush()
    return inv
