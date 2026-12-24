"""Deterministic stand-ins for LLM classifiers — no network, stable scores."""

from __future__ import annotations

import hashlib
import re
from typing import Any


def _stable_unit(seed: str) -> float:
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) / 0xFFFFFFFF


def classify_support_ticket(subject: str, body: str) -> dict[str, Any]:
    """Map ticket text to a FAQ category + confidence.

    High-confidence FAQ phrases hit ≥0.85 so the auto-draft path is easy to demo.
    Unknown wording falls to human queue.
    """
    text = f"{subject}\n{body}".lower()
    rules = [
        ("shipping", ("track", "shipping", "delivery", "where is my order")),
        ("returns", ("return", "refund", "exchange")),
        ("billing", ("invoice", "charge", "payment", "billing")),
        ("account", ("password", "login", "account", "reset")),
    ]
    for category, keywords in rules:
        if any(k in text for k in keywords):
            # Confidence climbs when more keywords match.
            hits = sum(1 for k in keywords if k in text)
            conf = min(0.72 + 0.08 * hits + 0.05 * _stable_unit(category + text[:40]), 0.98)
            return {"category": category, "confidence": round(conf, 3)}

    conf = 0.45 + 0.2 * _stable_unit(text[:80])
    return {"category": "general", "confidence": round(min(conf, 0.79), 3)}


FAQ_DRAFTS = {
    "shipping": (
        "Thanks for writing in. You can track your shipment from the order page "
        "using the tracking number we emailed after dispatch. Typical transit is 2–5 business days."
    ),
    "returns": (
        "Sorry the item didn't work out. Start a return from your order history within 30 days; "
        "once we receive it we'll refund the original payment method."
    ),
    "billing": (
        "For billing questions, reply with the invoice number and the charge date. "
        "We'll confirm the line items and correct anything that looks off."
    ),
    "account": (
        "Use the 'Forgot password' link on the sign-in page. If that fails, reply here and "
        "we'll reset access after a quick identity check."
    ),
}


def draft_faq_reply(category: str) -> str:
    return FAQ_DRAFTS.get(category, "Thanks for contacting support — a teammate will follow up shortly.")


def score_lead(email: str, company: str = "", source: str = "") -> int:
    """0–100 score from email domain + company length + source hint."""
    score = 35
    domain = email.split("@")[-1].lower() if "@" in email else ""
    free = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com"}
    if domain and domain not in free:
        score += 25
    if company and len(company) > 3:
        score += 15
    if source in {"webinar", "referral", "partner"}:
        score += 20
    elif source in {"ads", "cold"}:
        score += 5
    # Tiny deterministic jitter so identical inputs stay identical.
    score += int(_stable_unit(email.lower()) * 10)
    return max(0, min(100, score))


def extract_invoice_from_xml(xml_text: str) -> dict[str, Any]:
    """Tiny XML field grabber — enough for the demo without a full parser dependency."""

    def tag(name: str) -> str:
        m = re.search(rf"<{name}[^>]*>(.*?)</{name}>", xml_text, re.I | re.S)
        return (m.group(1).strip() if m else "")

    amount_raw = tag("Amount") or tag("Total") or "0"
    try:
        amount = float(amount_raw.replace(",", "."))
    except ValueError:
        amount = 0.0
    return {
        "invoice_number": tag("InvoiceNumber") or tag("Number") or "UNKNOWN",
        "vendor_name": tag("Vendor") or tag("Supplier") or "Unknown vendor",
        "amount": amount,
        "currency": tag("Currency") or "EUR",
        "confidence": 0.92,
    }


def extract_invoice_from_pdf_meta(meta: dict[str, Any]) -> dict[str, Any]:
    """PDF path is mocked: callers pass pre-extracted meta fields."""
    return {
        "invoice_number": str(meta.get("invoice_number") or meta.get("number") or "PDF-UNKNOWN"),
        "vendor_name": str(meta.get("vendor_name") or meta.get("vendor") or "Unknown vendor"),
        "amount": float(meta.get("amount") or 0),
        "currency": str(meta.get("currency") or "EUR"),
        "confidence": float(meta.get("confidence") or 0.88),
    }
