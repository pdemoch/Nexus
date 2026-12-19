import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()


def _boolean_setting(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean value")


class Settings:
    database_url = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://nexus:nexus_local@127.0.0.1:5434/nexus2",
    )
    gobi_base_url = os.getenv(
        "GOBI_API_URL",
        "https://gobi-api.lineaalimentos.com.br",
    ).rstrip("/")
    prometheus_url = os.getenv(
        "PROMETHEUS_URL",
        "http://prometheus:9090",
    ).rstrip("/")
    gobi_token = os.getenv("GOBI_TOKEN", "").strip()
    data_dir = Path(os.getenv("DATA_DIR", "./data/bronze")).resolve()
    gobi_timeout_seconds = float(os.getenv("GOBI_TIMEOUT_SECONDS", "400"))
    gobi_max_retries = int(os.getenv("GOBI_MAX_RETRIES", "3"))
    worker_poll_seconds = float(os.getenv("WORKER_POLL_SECONDS", "2"))
    worker_stale_minutes = int(os.getenv("WORKER_STALE_MINUTES", "30"))
    pipeline_refresh_seconds = int(os.getenv("PIPELINE_REFRESH_SECONDS", "1800"))
    pipeline_scheduler_enabled = _boolean_setting(
        "PIPELINE_SCHEDULER_ENABLED",
        default=False,
    )
    worker_replicas = int(os.getenv("WORKER_REPLICAS", "18"))
    timezone = ZoneInfo(os.getenv("NEXUS_TIMEZONE", "America/Sao_Paulo"))


settings = Settings()


def business_today():
    from datetime import datetime

    return datetime.now(settings.timezone).date()
