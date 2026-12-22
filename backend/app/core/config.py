from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Nexora AI API"
    api_v1_prefix: str = "/api/v1"
    environment: Literal["development", "test", "production"] = "development"

    database_url: str = "postgresql+psycopg://nexora_app:change_me@localhost:5432/nexora"

    secret_key: str = "dev-only-insecure-secret-key-replace-in-production-32chars"
    encryption_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    cors_origins: str = "http://localhost:5173"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    refresh_cookie_name: str = "nexora_refresh"

    storage_backend: Literal["local", "s3"] = "local"
    local_storage_path: str = "./var/storage"
    s3_endpoint_url: str = ""
    s3_bucket_name: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_region: str = "auto"

    max_upload_size_mb: int = 25
    max_upload_rows: int = 250_000
    max_upload_columns: int = 200
    enable_external_automations: bool = False
    log_level: str = "INFO"

    default_llm_provider: Literal["openai", "gemini", "anthropic"] = "gemini"
    openai_api_key: str = ""
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    research_provider: Literal["none", "tavily", "brave"] = "none"
    tavily_api_key: str = ""
    brave_api_key: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_scheme(cls, value: str) -> str:
        # Render injects postgres:// or postgresql:// URLs; SQLAlchemy 2 uses postgresql+psycopg://
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return "postgresql+psycopg://" + value[len("postgres://") :]
            if value.startswith("postgresql://"):
                return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.environment == "production":
            if len(self.secret_key) < 32 or "dev-only" in self.secret_key:
                raise ValueError("SECRET_KEY must be a strong >=32 char secret in production.")
            if not self.encryption_key:
                raise ValueError("ENCRYPTION_KEY (Fernet key) must be configured in production.")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
