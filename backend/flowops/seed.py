"""Seed demo users, owners, catalog, and a few sample records."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from flowops.auth import hash_password
from flowops.models import Contact, LeadOwner, Product, Ticket, User, Vendor


def seed_all(db: Session) -> None:
    if db.scalar(select(User).where(User.email == "ops@bottega.local")) is None:
        db.add(
            User(
                email="ops@bottega.local",
                password_hash=hash_password("password123"),
                name="Ops Desk",
                role="ops",
            )
        )

    if db.scalar(select(LeadOwner).limit(1)) is None:
        db.add_all(
            [
                LeadOwner(name="Ada Ricci", email="ada@bottega.local"),
                LeadOwner(name="Marco Bellini", email="marco@bottega.local"),
                LeadOwner(name="Sofia Conti", email="sofia@bottega.local"),
            ]
        )

    if db.scalar(select(Vendor).limit(1)) is None:
        db.add_all(
            [
                Vendor(name="Nordic Paper Co", email="ap@nordicpaper.example"),
                Vendor(name="Alps Packaging", email="billing@alpspack.example"),
            ]
        )

    if db.scalar(select(Product).limit(1)) is None:
        db.add_all(
            [
                Product(sku="MUG-01", name="Studio Mug", stock=40, price=18.0),
                Product(sku="TOTE-02", name="Canvas Tote", stock=25, price=32.0),
                Product(sku="LAMP-03", name="Desk Lamp", stock=8, price=79.0),
            ]
        )

    if db.scalar(select(Contact).limit(1)) is None:
        db.add_all(
            [
                Contact(
                    email="newsletter@example.com",
                    name="Newsletter Friend",
                    company="Example GmbH",
                    score=40,
                    consented=True,
                    nurture_step=0,
                ),
                Contact(
                    email="optedout@example.com",
                    name="Opted Out",
                    company="",
                    score=20,
                    consented=False,
                    unsubscribed=True,
                    nurture_step=1,
                ),
            ]
        )

    if db.scalar(select(Ticket).limit(1)) is None:
        db.add(
            Ticket(
                subject="Where is my order?",
                body="I ordered last week and need the tracking number for shipping.",
                category="shipping",
                confidence=0.9,
                status="auto_draft",
                draft_reply="Thanks — check your order page for tracking.",
            )
        )

    db.commit()
