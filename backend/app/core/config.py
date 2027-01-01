"""Environment-backed backend configuration."""
from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_ROOT / ".env")


def _resolve_path(raw: str, default_relative: str) -> Path:
    candidate = Path(raw) if raw else Path(default_relative)
    return candidate if candidate.is_absolute() else (BACKEND_ROOT / candidate).resolve()


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    env: str
    database_path: Path
    seed_demo_data: bool
    cors_origins: tuple[str, ...]
    log_file: Path | None
    openai_api_key: str
    openai_model: str
    public_base_url: str
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_phone_number: str
    vapi_webhook_secret: str
    retell_webhook_secret: str


def load_settings() -> Settings:
    raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    origins = tuple(item.strip() for item in raw_origins.split(",") if item.strip())
    raw_log_file = os.getenv("LOG_FILE", "").strip()
    return Settings(
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        env=os.getenv("ENV", "development").lower(),
        database_path=_resolve_path(os.getenv("DATABASE_PATH", ""), "data/patients.sqlite"),
        seed_demo_data=os.getenv("SEED_DEMO_DATA", "false").lower() in ("1", "true", "yes"),
        cors_origins=origins,
        log_file=_resolve_path(raw_log_file, "logs/app.log") if raw_log_file else None,
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
        public_base_url=os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/"),
        twilio_account_sid=os.getenv("TWILIO_ACCOUNT_SID", "").strip(),
        twilio_auth_token=os.getenv("TWILIO_AUTH_TOKEN", "").strip(),
        twilio_phone_number=os.getenv("TWILIO_PHONE_NUMBER", "").strip(),
        vapi_webhook_secret=os.getenv("VAPI_WEBHOOK_SECRET", "").strip(),
        retell_webhook_secret=os.getenv("RETELL_WEBHOOK_SECRET", "").strip(),
    )


settings = load_settings()
