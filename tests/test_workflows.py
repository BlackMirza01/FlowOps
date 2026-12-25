"""Happy paths for W1–W6, failure→E1, lead dedupe, unsubscribe, approval gate."""


from flowops.models import Contact, DeadLetter, RunLog
from flowops.workflows.runner import run_workflow

SAMPLE_XML = """
<Invoice>
  <InvoiceNumber>INV-1001</InvoiceNumber>
  <Vendor>Nordic Paper Co</Vendor>
  <Amount>250.50</Amount>
  <Currency>EUR</Currency>
</Invoice>
"""

BIG_XML = """
<Invoice>
  <InvoiceNumber>INV-9001</InvoiceNumber>
  <Vendor>Alps Packaging</Vendor>
  <Amount>1500.00</Amount>
  <Currency>EUR</Currency>
</Invoice>
"""


def test_login(client):
    c, _, _ = client
    bad = c.post("/auth/login", json={"email": "ops@bottega.local", "password": "nope"})
    assert bad.status_code == 401
    ok = c.post("/auth/login", json={"email": "ops@bottega.local", "password": "password123"})
    assert ok.status_code == 200
    assert ok.json()["user"]["email"] == "ops@bottega.local"


def test_w1_invoice_happy_path(client, auth_header):
    c, Session, tmp = client
    r = c.post(
        "/workflows/w1_invoice/run",
        headers=auth_header,
        json={"payload": {"xml": SAMPLE_XML, "filename": "inv-1001.xml"}},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "success"
    assert body["output_payload"]["accounting_ref"] == "AP-INV-1001"
    assert (tmp / "files" / "invoices").exists()


def test_w1_approval_gate(client, auth_header, approver_header):
    c, Session, _ = client
    r = c.post(
        "/workflows/w1_invoice/run",
        headers=auth_header,
        json={"payload": {"xml": BIG_XML}},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "waiting_approval"
    invoice_id = r.json()["output_payload"]["invoice_id"]

    pending = c.get("/ops/approvals", headers=auth_header)
    assert any(i["id"] == invoice_id for i in pending.json())

    decided = c.post(
        f"/ops/approvals/{invoice_id}",
        headers=approver_header,
        json={"approve": True},
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "posted"


def test_w1_duplicate_fails_to_error_log(client, auth_header):
    c, Session, tmp = client
    first = c.post(
        "/workflows/w1_invoice/run",
        headers=auth_header,
        json={"payload": {"xml": SAMPLE_XML}},
    )
    assert first.json()["status"] == "success"
    second = c.post(
        "/workflows/w1_invoice/run",
        headers=auth_header,
        json={"payload": {"xml": SAMPLE_XML}},
    )
    assert second.json()["status"] == "failed"
    assert "Duplicate" in (second.json()["error_message"] or "")
    alerts = list((tmp / "alerts").glob("alert_*.json"))
    assert alerts, "E1 should write an alert file"


def test_w2_leads_and_dedupe(client, auth_header, signed_post):
    c, Session, tmp = client
    payload = {
        "email": "buyer@acme-corp.example",
        "name": "Buyer One",
        "company": "Acme Corp",
        "source": "referral",
    }
    a = signed_post("/workflows/webhooks/leads", payload)
    assert a.status_code == 200
    assert a.json()["status"] == "success"
    assert a.json()["output_payload"]["created"] is True
    score = a.json()["output_payload"]["score"]
    assert 0 <= score <= 100

    b = signed_post("/workflows/webhooks/leads", {**payload, "name": "Buyer One Updated"})
    assert b.json()["output_payload"]["created"] is False
    assert b.json()["output_payload"]["contact_id"] == a.json()["output_payload"]["contact_id"]

    db = Session()
    contacts = db.query(Contact).filter(Contact.email == "buyer@acme-corp.example").all()
    assert len(contacts) == 1
    db.close()

    if score >= 70:
        assert list((tmp / "outbox").glob("*.json")), "hot lead should email owner"


def test_w3_nurture_and_unsubscribe(client, auth_header):
    c, Session, tmp = client
    # Seed contact is consented at step 0.
    run = c.post(
        "/workflows/w3_nurture/run",
        headers=auth_header,
        json={"payload": {"email": "newsletter@example.com"}},
    )
    assert run.status_code == 200
    assert run.json()["status"] == "success"
    assert len(run.json()["output_payload"]["sent"]) == 1
    assert list((tmp / "outbox").glob("*.json"))

    stop = c.post("/workflows/nurture/unsubscribe", json={"email": "newsletter@example.com"})
    assert stop.status_code == 200
    assert stop.json()["unsubscribed"] is True

    again = c.post(
        "/workflows/w3_nurture/run",
        headers=auth_header,
        json={"payload": {"email": "newsletter@example.com"}},
    )
    assert again.json()["output_payload"]["sent"] == []


def test_w4_support_faq_and_sla(client, auth_header):
    c, _, _ = client
    faq = c.post(
        "/workflows/w4_support/run",
        headers=auth_header,
        json={
            "payload": {
                "subject": "Shipping delivery question",
                "body": "Where is my order? Need shipping tracking for delivery.",
            }
        },
    )
    assert faq.status_code == 200
    assert faq.json()["output_payload"]["status"] == "auto_draft"
    assert faq.json()["output_payload"]["confidence"] >= 0.85

    human = c.post(
        "/workflows/w4_support/run",
        headers=auth_header,
        json={"payload": {"subject": "Odd request", "body": "Something vague and new."}},
    )
    assert human.json()["output_payload"]["status"] == "human_queue"
    ticket_id = human.json()["output_payload"]["ticket_id"]

    esc = c.post(
        "/workflows/w4_support/run",
        headers=auth_header,
        json={"payload": {"mode": "escalate", "ticket_id": ticket_id, "simulate_hours": 5}},
    )
    assert esc.json()["status"] == "success"
    assert ticket_id in esc.json()["output_payload"]["escalated"]


def test_w5_orders_happy_and_dead_letter(client, auth_header, signed_post):
    c, Session, _ = client
    ok = signed_post(
        "/workflows/webhooks/orders",
        {
            "order_id": "ORD-1",
            "email": "shopper@example.com",
            "sku": "MUG-01",
            "qty": 2,
            "amount": 36.0,
            "payment_ok": True,
        },
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "success"
    assert ok.json()["output_payload"]["tracking"]

    # Exhaust retries into dead-letter.
    for _ in range(3):
        fail = signed_post(
            "/workflows/webhooks/orders",
            {
                "order_id": "ORD-FAIL",
                "email": "x@example.com",
                "sku": "MUG-01",
                "qty": 1,
                "amount": 18.0,
                "payment_ok": False,
            },
        )
    assert fail.json()["status"] == "failed"
    assert fail.json()["output_payload"].get("dead_letter") is True

    db = Session()
    assert db.query(DeadLetter).count() >= 1
    db.close()


def test_w6_reporting(client, auth_header):
    c, _, tmp = client
    r = c.post("/workflows/w6_reporting/run", headers=auth_header, json={"payload": {}})
    assert r.status_code == 200
    assert r.json()["status"] == "success"
    assert "snapshot_id" in r.json()["output_payload"]
    assert list((tmp / "outbox").glob("*.json"))


def test_ops_dashboard_summary(client, auth_header):
    c, _, _ = client
    # Produce a run so the feed is non-empty.
    c.post(
        "/workflows/w6_reporting/run",
        headers=auth_header,
        json={"payload": {}},
    )
    summary = c.get("/ops/summary", headers=auth_header)
    assert summary.status_code == 200
    body = summary.json()
    assert "kpis" in body
    assert "recent_runs" in body
    assert body["recent_runs"]


def test_failure_writes_run_log(client):
    c, Session, tmp = client
    db = Session()
    run = run_workflow(db, "w1_invoice", {"xml": "<Invoice><Amount>0</Amount></Invoice>"}, trigger="test")
    db.commit()
    assert run.status == "failed"
    assert db.get(RunLog, run.id) is not None
    assert list((tmp / "alerts").glob("alert_*.json"))
    db.close()
