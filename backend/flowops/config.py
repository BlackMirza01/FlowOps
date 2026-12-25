from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDERS = ("change-me", "changeme", "dev-secret", "replace-me")

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
OUTBOX_DIR = ROOT / "outbox"
FILES_DIR = ROOT / "files"
ALERTS_DIR = ROOT / "alerts"
WORKFLOWS_DIR = ROOT / "workflows"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FLOWOPS_", env_file=".env", extra="ignore")

    secret_key: str = Field(min_length=32)
    # Shared with the systems that call the public webhooks; used to sign request bodies.
    webhook_secret: str = Field(min_length=32)
    database_url: str = f"sqlite:///{DATA_DIR / 'flowops.db'}"
    token_expire_minutes: int = 60 * 12
    api_port: int = 8105
    cors_origins: str = "http://127.0.0.1:5205,http://localhost:5205"
    invoice_approval_threshold: float = 1000.0
    support_sla_hours: float = 4.0
    lead_alert_score: int = 70
    faq_confidence_gate: float = 0.85
    order_max_retries: int = 3
    seed_demo_data: bool = False
    # Shared password for the demo users; a random one is generated when empty
    demo_password: str = ""
    login_max_failures: int = 5
    login_window_seconds: int = 900
    max_webhook_body_bytes: int = 1_000_000

    @field_validator("secret_key", "webhook_secret")
    @classmethod
    def _no_placeholder(cls, value: str) -> str:
        if any(p in value.lower() for p in _PLACEHOLDERS):
            raise ValueError("secrets must not be placeholder values")
        return value


@lru_cache
def get_settings() -> Settings:
    for d in (DATA_DIR, OUTBOX_DIR, FILES_DIR, ALERTS_DIR, WORKFLOWS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    return Settings()  # type: ignore[call-arg]
