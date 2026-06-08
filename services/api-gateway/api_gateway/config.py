"""api-gateway settings."""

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
    SERVICE_NAME: str = "api-gateway"
    DEBUG: bool = False
    ENABLE_DOCS: bool = True

    PUBLIC_API_URL: str = "https://localhost"

    # Backend services
    AUTH_SERVICE_URL: str = "http://auth-service:8000"
    IAM_SERVICE_URL: str = "http://iam-service:8000"

    # JWT validation
    JWT_ISSUER: str = "https://localhost"
    JWT_AUDIENCE: str = "osint-platform-api"
    JWKS_FETCH_PATH: str = "/.well-known/jwks.json"
    JWKS_CACHE_TTL_SECONDS: int = 3600

    # Redis (shared with auth-service for JTI blacklist + rate limit)
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: str
    REDIS_DB_CACHE: int = 0
    REDIS_DB_RATELIMIT: int = 1

    # Inter-service HMAC (for the small number of internal POSTs we make)
    INTER_SERVICE_HMAC_SECRET: str
    INTER_SERVICE_TIMESTAMP_WINDOW_SECONDS: int = 30
    INTER_SERVICE_NONCE_TTL_SECONDS: int = 60

    # Proxy behavior
    UPSTREAM_TIMEOUT_SECONDS: float = 30.0
    UPSTREAM_CONNECT_TIMEOUT_SECONDS: float = 5.0
    MAX_BODY_BYTES: int = 1_048_576

    # Rate limits
    RATE_LIMIT_UNAUTH_PER_IP_PER_MIN: int = 60
    RATE_LIMIT_AUTH_PER_USER_PER_HOUR: int = 1000
    RATE_LIMIT_ADMIN_PER_USER_PER_HOUR: int = 5000

    # Telemetry
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://jaeger:4317"
    PROMETHEUS_METRICS_PORT: int = 9100

    # CORS
    # NoDecode prevents pydantic-settings from JSON-parsing the CSV env var;
    # the `_split_cors` validator below does the real work.
    CORS_ALLOWED_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["https://localhost"]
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
