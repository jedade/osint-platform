"""osint-orchestrator settings (Pydantic Settings)."""

from __future__ import annotations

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
    SERVICE_NAME: str = "osint-orchestrator"
    DEBUG: bool = False
    ENABLE_DOCS: bool = True

    PUBLIC_API_URL: str = "https://localhost"

    # Database (dedicated `osint_db` so engine output / blobs don't pollute IAM)
    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432
    OSINT_DB_NAME: str = "osint_db"
    OSINT_DB_USER: str = "osint_user"
    OSINT_DB_PASSWORD: str
    DB_POOL_SIZE: int = 10
    DB_POOL_MAX_OVERFLOW: int = 5
    DB_STATEMENT_TIMEOUT_MS: int = 15_000  # higher than auth/iam — scans persist 100s of records

    # Redis (shared for caching + future arq broker)
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: str
    REDIS_DB_CACHE: int = 4
    REDIS_DB_QUEUE: int = 5

    # Inter-service auth (HMAC, ready when orchestrator calls iam-service)
    INTER_SERVICE_HMAC_SECRET: str | None = None
    INTER_SERVICE_TIMESTAMP_WINDOW_SECONDS: int = 30

    # CORS — same allowlist as auth/iam (gateway is the real boundary)
    CORS_ALLOWED_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["https://localhost"]
    )

    # Engine runner defaults
    ENGINE_RUN_TIMEOUT_SECONDS: float = 30.0
    SCAN_MAX_CONCURRENT_ENGINES: int = 8

    # LLM providers (free chain — paid is opt-in via env)
    # Empty strings = provider disabled. The router skips disabled providers.
    GROQ_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    CEREBRAS_API_KEY: str = ""
    MISTRAL_API_KEY: str = ""
    LLM_PROVIDER_CHAIN: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["groq", "gemini", "cerebras", "mistral", "stub"]
    )

    # Telemetry
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://jaeger:4317"
    PROMETHEUS_METRICS_PORT: int = 9100

    # ----- Validators -----
    @field_validator("CORS_ALLOWED_ORIGINS", "LLM_PROVIDER_CHAIN", mode="before")
    @classmethod
    def _split_csv(cls, v: object) -> object:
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

    # ----- Derived properties -----
    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.OSINT_DB_USER}:{self.OSINT_DB_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.OSINT_DB_NAME}"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
