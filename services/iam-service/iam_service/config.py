"""iam-service settings (Pydantic Settings)."""

from __future__ import annotations

import base64
from enum import StrEnum
from functools import lru_cache

from typing import Annotated

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Environment(StrEnum):
    DEV = "dev"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    ENV: Environment = Environment.DEV
    LOG_LEVEL: str = "INFO"
    SERVICE_NAME: str = "iam-service"
    DEBUG: bool = False
    ENABLE_DOCS: bool = True

    PUBLIC_API_URL: str = "https://localhost"

    # Database
    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432
    IAM_DB_NAME: str = "iam_db"
    IAM_DB_USER: str = "iam_user"
    IAM_DB_PASSWORD: str
    DB_POOL_SIZE: int = 10
    DB_POOL_MAX_OVERFLOW: int = 5
    DB_STATEMENT_TIMEOUT_MS: int = 5000

    # Redis
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: str
    REDIS_DB_CACHE: int = 0
    REDIS_DB_STREAMS: int = 3

    # Inter-service HMAC
    INTER_SERVICE_HMAC_SECRET: str
    INTER_SERVICE_TIMESTAMP_WINDOW_SECONDS: int = 30
    INTER_SERVICE_NONCE_TTL_SECONDS: int = 60

    # Sessions / re-auth
    SESSION_REAUTH_REQUIRED_AFTER_HOURS: int = 12

    # Invitations
    INVITATION_TTL_HOURS: int = 168  # 7 days

    # Policy signing OTP
    POLICY_OTP_TTL_SECONDS: int = 600  # 10 min (NIST §5.1.3.3 alignment)

    # Account deletion grace (RGPD Art. 17 / Code du numérique Bénin Art. 391)
    DELETION_GRACE_DAYS: int = 30

    # SMTP — same shape as auth-service
    SMTP_HOST: str = "mailhog"
    SMTP_PORT: int = 1025
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = False
    SMTP_FROM_EMAIL: str = "no-reply@osint-platform.local"
    SMTP_FROM_NAME: str = "OSINT Platform"

    # Telemetry
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://jaeger:4317"
    PROMETHEUS_METRICS_PORT: int = 9100

    # CORS
    # NoDecode prevents pydantic-settings from JSON-parsing the CSV env var;
    # the `_split_cors` validator below does the real work.
    CORS_ALLOWED_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["https://localhost"]
    )

    # Event consumer
    EVENT_CONSUMER_GROUP: str = "iam-service-consumer"
    EVENT_CONSUMER_NAME: str = "iam-service-1"
    EVENT_STREAM_USER: str = "osint:events:user"

    # Platform admin bootstrap (used by seed script only)
    PLATFORM_ADMIN_EMAIL: str | None = None
    PLATFORM_ADMIN_FULL_NAME: str = "Platform Administrator"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.IAM_DB_USER}:{self.IAM_DB_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.IAM_DB_NAME}"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}"

    @property
    def inter_service_secret_bytes(self) -> bytes:
        padded = self.INTER_SERVICE_HMAC_SECRET + "=" * (-len(self.INTER_SERVICE_HMAC_SECRET) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        if len(raw) < 32:
            raise ValueError("INTER_SERVICE_HMAC_SECRET must decode to ≥32 bytes")
        return raw

    @field_validator("CORS_ALLOWED_ORIGINS", mode="before")
    @classmethod
    def _split_cors(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @model_validator(mode="after")
    def _prod_safety(self) -> Settings:
        if self.ENV is Environment.PRODUCTION:
            if self.DEBUG:
                raise ValueError("DEBUG forbidden in production")
            if self.ENABLE_DOCS:
                raise ValueError("ENABLE_DOCS forbidden in production")
            if any(o.startswith("http://") for o in self.CORS_ALLOWED_ORIGINS):
                raise ValueError("http:// origins forbidden in production")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
