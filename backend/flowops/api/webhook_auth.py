"""Signature check for the public webhooks.

Callers send `X-Signature: sha256=<hex>` where the digest is an HMAC-SHA256 of the
raw request body keyed with FLOWOPS_WEBHOOK_SECRET.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from fastapi import HTTPException, Request, status

from flowops.config import get_settings


def sign_body(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


async def verified_json(request: Request) -> dict[str, Any]:
    settings = get_settings()
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > settings.max_webhook_body_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Payload too large")

    body = await request.body()
    if len(body) > settings.max_webhook_body_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Payload too large")

    sent = request.headers.get("x-signature", "")
    expected = sign_body(body, settings.webhook_secret)
    if not hmac.compare_digest(sent.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid webhook signature")

    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Body must be JSON") from None
    if not isinstance(payload, dict):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Body must be a JSON object")
    return payload
