import pytest
from flowops.config import Settings
from pydantic import ValidationError

GOOD = "k" * 40


@pytest.mark.parametrize("missing", ["FLOWOPS_SECRET_KEY", "FLOWOPS_WEBHOOK_SECRET"])
def test_secrets_are_required(monkeypatch, missing):
    monkeypatch.setenv("FLOWOPS_SECRET_KEY", GOOD)
    monkeypatch.setenv("FLOWOPS_WEBHOOK_SECRET", GOOD)
    monkeypatch.delenv(missing)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_placeholder_secret_is_rejected(monkeypatch):
    monkeypatch.setenv("FLOWOPS_SECRET_KEY", "flowops-dev-secret-change-me-before-prod")
    monkeypatch.setenv("FLOWOPS_WEBHOOK_SECRET", GOOD)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_demo_data_is_off_by_default(monkeypatch):
    monkeypatch.setenv("FLOWOPS_SECRET_KEY", GOOD)
    monkeypatch.setenv("FLOWOPS_WEBHOOK_SECRET", GOOD)
    assert Settings(_env_file=None).seed_demo_data is False


def test_demo_password_is_read_from_env_file(monkeypatch, tmp_path):
    monkeypatch.delenv("FLOWOPS_DEMO_PASSWORD", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("FLOWOPS_SECRET_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\nFLOWOPS_WEBHOOK_SECRET=yyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyy\nFLOWOPS_DEMO_PASSWORD=from-env-file\n")
    assert Settings(_env_file=env_file).demo_password == "from-env-file"
