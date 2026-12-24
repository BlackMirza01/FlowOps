"""Mailpit stand-in: drop .eml-ish JSON files into outbox/."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from flowops.config import OUTBOX_DIR, get_settings


def write_email(
    *,
    to: str,
    subject: str,
    body: str,
    from_addr: str = "noreply@bottega.local",
    meta: dict[str, Any] | None = None,
) -> Path:
    get_settings()  # ensure dirs exist
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
    path = OUTBOX_DIR / f"{stamp}_{uuid4().hex[:8]}.json"
    payload = {
        "from": from_addr,
        "to": to,
        "subject": subject,
        "body": body,
        "sent_at": datetime.utcnow().isoformat() + "Z",
        "meta": meta or {},
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path
