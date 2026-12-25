import json

import pytest
from flowops.api.webhook_auth import sign_body
from flowops.config import get_settings
from flowops.services import storage

ORDER = {"order_id": "ORD-SEC-1", "email": "buyer@example.com", "sku": "MUG-01", "qty": 1, "amount": 18.0}


def test_webhook_without_signature_is_rejected(client):
    c, _, _ = client
    assert c.post("/workflows/webhooks/orders", json=ORDER).status_code == 401
    assert c.post("/workflows/webhooks/leads", json={"email": "a@b.example"}).status_code == 401


def test_webhook_with_wrong_signature_is_rejected(client, signed_post):
    assert signed_post("/workflows/webhooks/orders", ORDER, secret="x" * 40).status_code == 401


def test_signature_must_cover_the_exact_body(client):
    c, _, _ = client
    body = json.dumps(ORDER).encode()
    sig = sign_body(body, get_settings().webhook_secret)
    tampered = json.dumps({**ORDER, "amount": 0.01}).encode()
    r = c.post("/workflows/webhooks/orders", content=tampered, headers={"X-Signature": sig})
    assert r.status_code == 401


def test_oversized_webhook_body_is_rejected(client, monkeypatch):
    c, _, _ = client
    monkeypatch.setattr(get_settings(), "max_webhook_body_bytes", 50)
    body = json.dumps(ORDER).encode()
    sig = sign_body(body, get_settings().webhook_secret)
    r = c.post("/workflows/webhooks/orders", content=body, headers={"X-Signature": sig})
    assert r.status_code == 413


def test_order_without_payment_flag_is_not_treated_as_paid(client, signed_post):
    payload = {**ORDER, "order_id": "ORD-SEC-2"}
    r = signed_post("/workflows/webhooks/orders", payload)
    assert r.status_code == 200
    assert r.json()["status"] == "failed"


def test_webhook_cannot_use_force_fail_hook(client, signed_post):
    payload = {**ORDER, "order_id": "ORD-SEC-3", "payment_ok": True, "force_fail": "stock"}
    r = signed_post("/workflows/webhooks/orders", payload)
    assert r.json()["status"] == "success"


def test_ops_role_cannot_approve_invoices(client, auth_header):
    c, _, _ = client
    r = c.post("/ops/approvals/1", headers=auth_header, json={"approve": True})
    assert r.status_code == 403


def test_approvals_require_authentication(client):
    c, _, _ = client
    assert c.post("/ops/approvals/1", json={"approve": True}).status_code == 401


def test_repeated_bad_logins_are_throttled(client):
    c, _, _ = client
    creds = {"email": "throttle-test@bottega.local", "password": "wrong"}
    for _ in range(5):
        assert c.post("/auth/login", json=creds).status_code == 401
    blocked = c.post("/auth/login", json=creds)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_read_relative_stays_inside_files_dir(client):
    storage.save_text("hello", filename="note.txt", folder="docs")
    with pytest.raises(ValueError):
        storage.read_relative("../outbox/../../etc/passwd")
