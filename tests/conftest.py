import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("FLOWOPS_SECRET_KEY", "test-only-key-0123456789abcdef0123456789")
os.environ.setdefault("FLOWOPS_WEBHOOK_SECRET", "test-only-webhook-0123456789abcdef012345")

from flowops.config import get_settings  # noqa: E402
from flowops.database import Base, get_db  # noqa: E402
from flowops.main import app  # noqa: E402
from flowops.seed import seed_all  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    get_settings.cache_clear()

    import flowops.config as cfg
    import flowops.database as database
    import flowops.services.outbox as outbox
    import flowops.services.storage as storage
    import flowops.workflows.error as error_mod

    for name in ("outbox", "files", "alerts", "data"):
        (tmp_path / name).mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(cfg, "OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.setattr(cfg, "FILES_DIR", tmp_path / "files")
    monkeypatch.setattr(cfg, "ALERTS_DIR", tmp_path / "alerts")
    monkeypatch.setattr(cfg, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(outbox, "OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.setattr(storage, "FILES_DIR", tmp_path / "files")
    monkeypatch.setattr(error_mod, "ALERTS_DIR", tmp_path / "alerts")

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _pragma(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", TestingSession)

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    seed_all(db, demo_password="password123")
    db.close()

    def _override():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override

    with TestClient(app) as c:
        yield c, TestingSession, tmp_path

    app.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.fixture()
def approver_header(client):
    c, _, _ = client
    r = c.post("/auth/login", json={"email": "approver@bottega.local", "password": "password123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def signed_post(client):
    """POST JSON to a webhook with a valid HMAC signature."""
    import json

    from flowops.api.webhook_auth import sign_body
    from flowops.config import get_settings

    c, _, _ = client

    def _post(path, payload, *, secret=None):
        body = json.dumps(payload).encode()
        sig = sign_body(body, secret or get_settings().webhook_secret)
        return c.post(path, content=body, headers={"Content-Type": "application/json", "X-Signature": sig})

    return _post


@pytest.fixture()
def auth_header(client):
    c, _, _ = client
    r = c.post("/auth/login", json={"email": "ops@bottega.local", "password": "password123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
