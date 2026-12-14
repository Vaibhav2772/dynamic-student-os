"""Environment configuration and local_data directory bootstrapper."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]

# Load root .env if present (without overriding explicit test environment variables)
_root_env = REPO_ROOT / ".env"
if _root_env.exists():
    load_dotenv(_root_env, override=False)


def _clean_secret(val: str | None) -> str:
    if not val:
        return ""
    stripped = val.strip()
    if stripped.lower().startswith("your_"):
        return ""
    return stripped


class Settings(BaseSettings):
    """Centralized application settings driven by environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(_root_env),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development", alias="APP_ENV")
    backend_host: str = Field(default="127.0.0.1", alias="BACKEND_HOST")
    backend_port: int = Field(default=8000, alias="BACKEND_PORT")
    frontend_origin: str = Field(default="http://localhost:3000", alias="FRONTEND_ORIGIN")

    local_data_dir_raw: str = Field(default="./local_data", alias="LOCAL_DATA_DIR")
    database_url_raw: str = Field(default="sqlite:///./local_data/student_os.db", alias="DATABASE_URL")
    agno_db_path_raw: str = Field(default="./local_data/agno_sessions.db", alias="AGNO_DB_PATH")

    # Env-driven Gemini & Agno settings
    google_api_key_raw: str = Field(default="", alias="GOOGLE_API_KEY")
    gemini_api_key_raw: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model_id: str = Field(default="gemini-3-flash-preview", alias="GEMINI_MODEL_ID")
    gemini_fallback_model_id: str = Field(
        default="gemini-3.5-flash-lite", alias="GEMINI_FALLBACK_MODEL_ID"
    )
    gemini_fallback_models_raw: str = Field(
        default="gemini-3.5-flash-lite,gemini-3.1-flash-lite",
        alias="GEMINI_FALLBACK_MODELS",
    )
    gemini_embedding_model_id: str = Field(
        default="gemini-embedding-001", alias="GEMINI_EMBEDDING_MODEL_ID"
    )
    gemini_request_timeout_sec: int = Field(default=90, alias="GEMINI_REQUEST_TIMEOUT_SEC")
    max_retries: int = Field(default=2, alias="MAX_RETRIES")

    # Google Calendar OAuth2
    google_oauth_client_secrets_raw: str = Field(
        default="./local_data/google_client_secret.json",
        alias="GOOGLE_OAUTH_CLIENT_SECRETS_FILE",
    )
    google_oauth_token_raw: str = Field(
        default="./local_data/google_token.json",
        alias="GOOGLE_OAUTH_TOKEN_FILE",
    )
    google_oauth_redirect_uri: str = Field(
        default="http://localhost:8000/api/integrations/google-calendar/callback",
        alias="GOOGLE_OAUTH_REDIRECT_URI",
    )
    google_calendar_name: str = Field(default="Student OS", alias="GOOGLE_CALENDAR_NAME")

    # n8n automation webhooks
    n8n_ingest_api_key: str = Field(
        default="student_os_local_ingest_secret", alias="N8N_INGEST_API_KEY"
    )
    n8n_webhook_exam_reminders_url: str = Field(default="", alias="N8N_WEBHOOK_EXAM_REMINDERS_URL")
    n8n_webhook_morning_digest_url: str = Field(default="", alias="N8N_WEBHOOK_MORNING_DIGEST_URL")
    n8n_webhook_weekly_iou_digest_url: str = Field(
        default="", alias="N8N_WEBHOOK_WEEKLY_IOU_DIGEST_URL"
    )
    n8n_webhook_hackathon_alert_url: str = Field(
        default="", alias="N8N_WEBHOOK_HACKATHON_ALERT_URL"
    )

    def resolve_repo_path(self, raw_path: str) -> Path:
        p = Path(raw_path)
        if p.is_absolute():
            return p.resolve()
        return (REPO_ROOT / p).resolve()

    @property
    def local_data_dir(self) -> Path:
        return self.resolve_repo_path(self.local_data_dir_raw)

    @property
    def vault_dir(self) -> Path:
        return (self.local_data_dir / "vault").resolve()

    @property
    def ml_models_dir(self) -> Path:
        return (self.local_data_dir / "ml_models").resolve()

    @property
    def exports_dir(self) -> Path:
        return (self.local_data_dir / "exports").resolve()

    @property
    def agno_db_path(self) -> Path:
        return self.resolve_repo_path(self.agno_db_path_raw)

    @property
    def database_url(self) -> str:
        url = self.database_url_raw.strip()
        if url.startswith("sqlite:///./") or url.startswith("sqlite:///local_data"):
            rel = url.replace("sqlite:///", "", 1)
            abs_db = self.resolve_repo_path(rel)
            abs_db.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{abs_db.as_posix()}"
        return url

    @property
    def google_api_key(self) -> str:
        key = _clean_secret(self.google_api_key_raw) or _clean_secret(self.gemini_api_key_raw)
        if not key:
            key = _clean_secret(os.getenv("GOOGLE_API_KEY")) or _clean_secret(
                os.getenv("GEMINI_API_KEY")
            )
        return key

    @property
    def fallback_model_chain(self) -> List[str]:
        chain: List[str] = []
        for candidate in [
            self.gemini_model_id,
            self.gemini_fallback_model_id,
            *self.gemini_fallback_models_raw.split(","),
        ]:
            cleaned = candidate.strip()
            if cleaned and cleaned not in chain:
                chain.append(cleaned)
        return chain

    def ensure_local_dirs(self) -> None:
        """Ensure all local-first persistence directories exist."""
        self.local_data_dir.mkdir(parents=True, exist_ok=True)
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.ml_models_dir.mkdir(parents=True, exist_ok=True)
        self.exports_dir.mkdir(parents=True, exist_ok=True)
        self.agno_db_path.parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_local_dirs()
    return settings
