"""Typed settings. All values come from environment variables prefixed ``FWC_``.

Secrets (JWT signing secret, credential encryption keys, database password) are never
given defaults that would work in production: production start-up fails fast when they
are missing or weak.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Environment = Literal["development", "test", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FWC_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Environment = "development"
    api_prefix: str = "/api/v1"

    database_url: str = Field(
        default="postgresql+asyncpg://fixwithclicks@127.0.0.1:55432/fixwithclicks",
        description="SQLAlchemy async URL. PostgreSQL (asyncpg) in all real deployments.",
    )
    database_echo: bool = False

    jwt_secret: SecretStr = Field(default=SecretStr(""), description=">= 32 random characters")
    jwt_issuer: str = "fixwithclicks"
    access_token_minutes: int = Field(default=15, ge=1, le=120)
    refresh_token_days: int = Field(default=7, ge=1, le=60)

    #: Comma-separated Fernet keys. The first key encrypts; all keys decrypt (rotation).
    credential_encryption_keys: SecretStr = Field(default=SecretStr(""))

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:1420",
            "http://127.0.0.1:1420",
            "http://tauri.localhost",
            "https://tauri.localhost",
            "tauri://localhost",
        ]
    )

    login_rate_limit_attempts: int = Field(default=5, ge=1)
    login_rate_limit_window_seconds: int = Field(default=300, ge=10)

    log_level: str = "INFO"
    log_json: bool = True

    #: Allow administrators to configure the deterministic mock provider.
    allow_mock_provider: bool = True
    #: Allow provider endpoints on private/loopback addresses (local development only).
    allow_private_provider_endpoints: bool = False

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    @model_validator(mode="after")
    def _validate_secrets(self) -> Settings:
        if self.environment == "production":
            if len(self.jwt_secret.get_secret_value()) < 32:
                raise ValueError("FWC_JWT_SECRET must be at least 32 characters in production")
            if not self.credential_encryption_keys.get_secret_value():
                raise ValueError("FWC_CREDENTIAL_ENCRYPTION_KEYS is required in production")
            if self.database_url.startswith("sqlite"):
                raise ValueError("SQLite is not supported in production; use PostgreSQL")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
