"""Mock shop / CRM / helpdesk / accounting endpoints with seed data."""

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from flowops.auth import get_current_user
from flowops.database import get_db
from flowops.models import (
    AccountingEntry,
    Contact,
    Invoice,
    Product,
    ShopOrder,
    Ticket,
    User,
    Vendor,
)

router = APIRouter(prefix="/mocks", tags=["mocks"])


class LeadIn(BaseModel):
    email: str = Field(min_length=3)
    name: str = ""
    company: str = ""
    source: str = "api"
    consented: bool = True


class TicketIn(BaseModel):
    subject: str
    body: str = ""


class OrderIn(BaseModel):
    order_id: str
    email: str = Field(min_length=3)
    sku: str
    qty: int = 1
    amount: float = 0
    payment_ok: bool = True


@router.get("/shop/products")
def list_products(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [
        {"id": p.id, "sku": p.sku, "name": p.name, "stock": p.stock, "price": p.price}
        for p in db.scalars(select(Product).order_by(Product.sku))
    ]


@router.get("/shop/orders")
def list_orders(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [
        {
            "id": o.id,
            "external_id": o.external_id,
            "email": o.email,
            "sku": o.sku,
            "qty": o.qty,
            "amount": o.amount,
            "payment_status": o.payment_status,
            "fulfillment": o.fulfillment,
            "tracking": o.tracking,
            "retries": o.retries,
        }
        for o in db.scalars(select(ShopOrder).order_by(ShopOrder.id.desc()).limit(100))
    ]


@router.get("/crm/contacts")
def list_contacts(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [
        {
            "id": c.id,
            "email": c.email,
            "name": c.name,
            "company": c.company,
            "score": c.score,
            "owner_id": c.owner_id,
            "consented": c.consented,
            "unsubscribed": c.unsubscribed,
            "nurture_step": c.nurture_step,
        }
        for c in db.scalars(select(Contact).order_by(Contact.id.desc()).limit(200))
    ]


@router.get("/helpdesk/tickets")
def list_tickets(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [
        {
            "id": t.id,
            "subject": t.subject,
            "category": t.category,
            "confidence": t.confidence,
            "status": t.status,
            "draft_reply": t.draft_reply,
            "created_at": t.created_at.isoformat() + "Z",
        }
        for t in db.scalars(select(Ticket).order_by(Ticket.id.desc()).limit(100))
    ]


@router.get("/accounting/entries")
def list_entries(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [
        {
            "id": e.id,
            "ref": e.ref,
            "amount": e.amount,
            "entry_type": e.entry_type,
            "meta": e.meta,
            "created_at": e.created_at.isoformat() + "Z",
        }
        for e in db.scalars(select(AccountingEntry).order_by(AccountingEntry.id.desc()).limit(100))
    ]


@router.get("/accounting/vendors")
def list_vendors(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [{"id": v.id, "name": v.name, "email": v.email} for v in db.scalars(select(Vendor))]


@router.get("/accounting/invoices")
def list_invoices(
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = select(Invoice).order_by(Invoice.id.desc())
    if status:
        q = q.where(Invoice.status == status)
    rows = db.scalars(q.limit(100))
    return [
        {
            "id": i.id,
            "invoice_number": i.invoice_number,
            "amount": i.amount,
            "currency": i.currency,
            "status": i.status,
            "vendor_id": i.vendor_id,
            "source_file": i.source_file,
            "extracted": i.extracted,
        }
        for i in rows
    ]
