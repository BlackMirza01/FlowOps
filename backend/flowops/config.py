from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
OUTBOX_DIR = ROOT / "outbox"
FILES_DIR = ROOT / "files"
ALERTS_DIR = ROOT / "alerts"
WORKFLOWS_DIR = ROOT / "workflows"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FLOWOPS_", env_file=".env", extra="ignore")

    secret_key: str = "flowops-dev-secret-change-me-before-prod"
    database_url: str = f"sqlite:///{DATA_DIR / 'flowops.db'}"
    token_expire_minutes: int = 60 * 12
    api_port: int = 8105
    cors_origins: str = "http://127.0.0.1:5205,http://localhost:5205"
    invoice_approval_threshold: float = 1000.0
    support_sla_hours: float = 4.0
    lead_alert_score: int = 70
    faq_confidence_gate: float = 0.85
    order_max_retries: int = 3


@lru_cache
def get_settings() -> Settings:
    for d in (DATA_DIR, OUTBOX_DIR, FILES_DIR, ALERTS_DIR, WORKFLOWS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    return Settings()
