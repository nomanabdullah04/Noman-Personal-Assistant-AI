"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_SQLITE_PATH = BACKEND_DIR / "noman_assistant.db"
DEFAULT_SQLITE_URL = f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"

load_dotenv(PROJECT_ROOT / ".env", override=False)
load_dotenv(BACKEND_DIR / ".env", override=False)


class Settings(BaseSettings):
    """Typed application settings backed by environment variables."""

    app_name: str = "Noman's Personal AI Assistant"
    app_version: str = "0.1.0"
    app_env: str = "development"
    debug: bool = True
    log_level: str = "INFO"

    database_url: str = DEFAULT_SQLITE_URL
    cors_origins: str = "http://localhost:5173"

    ai_primary_provider: str = "groq"
    ai_fallback_provider: str = ""
    ai_request_timeout_seconds: float = 20.0

    groq_api_key: SecretStr | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"

    ollama_enabled: bool = False
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"

    short_term_context_limit: int = 10

    owner_notification_webhook_url: str | None = None
    owner_whatsapp_number: str | None = None

    whatsapp_access_token: SecretStr | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_verify_token: SecretStr | None = None
    whatsapp_app_secret: SecretStr | None = None
    whatsapp_api_version: str = "v21.0"
    whatsapp_api_base_url: str = "https://graph.facebook.com"
    whatsapp_verify_signature: bool = True
    whatsapp_send_timeout_seconds: float = 15.0
    whatsapp_send_max_retries: int = 2

    tavily_api_key: SecretStr | None = None
    web_search_timeout_seconds: float = 10.0
    max_upload_file_bytes: int = 5 * 1024 * 1024
    rag_chunk_size: int = 500
    rag_chunk_overlap: int = 80

    admin_username: str | None = None
    admin_password_hash: SecretStr | None = None
    admin_jwt_secret: SecretStr | None = None
    admin_token_expire_minutes: int = 480

    rate_limit_enabled: bool = True
    rate_limit_default_per_minute: int = 120
    rate_limit_auth_per_minute: int = 10
    rate_limit_chat_per_minute: int = 40

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def default_database_url_if_empty(cls, value: object) -> str:
        """Fall back to local SQLite if DATABASE_URL is unset or blank."""
        if value is None or (isinstance(value, str) and not value.strip()):
            return DEFAULT_SQLITE_URL
        return str(value).strip()

    @field_validator("ai_primary_provider", mode="before")
    @classmethod
    def normalize_primary_provider(cls, value: object) -> str:
        """Normalize primary provider name with a safe default."""
        if value is None or not str(value).strip():
            return "groq"
        return str(value).strip().lower()

    @field_validator("ai_fallback_provider", mode="before")
    @classmethod
    def normalize_fallback_provider(cls, value: object) -> str:
        """Normalize optional fallback provider name."""
        if value is None:
            return ""
        cleaned = str(value).strip().lower()
        return "" if cleaned in {"none", "null", "off"} else cleaned

    @field_validator(
        "groq_api_key",
        "admin_password_hash",
        "admin_jwt_secret",
        "whatsapp_access_token",
        "whatsapp_verify_token",
        "whatsapp_app_secret",
        "tavily_api_key",
        mode="before",
    )
    @classmethod
    def empty_secret_to_none(cls, value: object) -> object:
        """Treat blank secret env values as None."""
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        """Return explicit non-wildcard CORS origins parsed from comma-separated config."""
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip() and origin.strip() != "*"
        ]

    @property
    def database_backend(self) -> str:
        """Return safe database dialect label without exposing credentials."""
        lowered = self.database_url.lower()
        if lowered.startswith("sqlite"):
            return "sqlite"
        if lowered.startswith("postgresql") or lowered.startswith("postgres"):
            return "postgresql"
        return "other"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
