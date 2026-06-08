"""Configuration via Pydantic Settings.

Settings come from env (12-factor). In production we ALSO refuse the
combination `ENV=production` + `DEBUG=true` to prevent footguns.
"""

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
    """All auth-service settings. Reads from env / .env / Docker secrets."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # --- Environment ---
    ENV: Environment = Environment.DEV
    LOG_LEVEL: str = "INFO"
    SERVICE_NAME: str = "auth-service"
    DEBUG: bool = False
    ENABLE_DOCS: bool = True

    PUBLIC_API_URL: str = "https://localhost"

    # --- Database (auth_db) ---
    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432
    AUTH_DB_NAME: str = "auth_db"
    AUTH_DB_USER: str = "auth_user"
    AUTH_DB_PASSWORD: str
    DB_POOL_SIZE: int = 10
    DB_POOL_MAX_OVERFLOW: int = 5
    DB_STATEMENT_TIMEOUT_MS: int = 5000

    # --- Redis ---
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: str
    REDIS_DB_CACHE: int = 0
    REDIS_DB_RATELIMIT: int = 1
    REDIS_DB_QUEUE: int = 2
    REDIS_DB_STREAMS: int = 3

    # --- JWT ---
    JWT_ISSUER: str = "https://localhost"
    JWT_AUDIENCE: str = "osint-platform-api"
    JWT_ACCESS_TTL_SECONDS: int = 900           # 15 min
    JWT_REFRESH_TTL_SECONDS: int = 2_592_000    # 30 days
    JWT_MFA_CHALLENGE_TTL_SECONDS: int = 600    # 10 min (NIST §5.1.3.3)
    JWT_REAUTH_TTL_SECONDS: int = 300
    JWT_MASTER_KEY: str                          # base64, decodes to 32 bytes

    # --- Inter-service HMAC ---
    INTER_SERVICE_HMAC_SECRET: str
    INTER_SERVICE_TIMESTAMP_WINDOW_SECONDS: int = 30
    INTER_SERVICE_NONCE_TTL_SECONDS: int = 60

    # --- Field encryption ---
    FIELD_ENCRYPTION_MASTER_KEY: str             # base64, 32 bytes

    # --- Argon2id (NIST §5.1.1.2) ---
    ARGON2_TIME_COST: int = 3
    ARGON2_MEMORY_COST: int = 65_536             # KiB
    ARGON2_PARALLELISM: int = 4

    # --- Session policy (ASVS V7, NIST §7.1/7.2) ---
    SESSION_IDLE_TIMEOUT_MINUTES: int = 30
    SESSION_ABSOLUTE_TIMEOUT_HOURS: int = 24
    SESSION_REAUTH_REQUIRED_AFTER_HOURS: int = 12

    # --- Lockout (NIST §5.2.2) ---
    LOCKOUT_THRESHOLD: int = 5
    LOCKOUT_DURATION_15MIN: int = 15
    LOCKOUT_DURATION_1H: int = 60
    LOCKOUT_DURATION_24H: int = 1440

    # --- Rate limits (per minute unless stated) ---
    RATE_LIMIT_LOGIN_PER_IP: int = 5
    RATE_LIMIT_LOGIN_PER_EMAIL_PER_HOUR: int = 10
    RATE_LIMIT_REGISTER_PER_IP_PER_HOUR: int = 3
    RATE_LIMIT_MFA_VERIFY_PER_10MIN: int = 5
    RATE_LIMIT_REFRESH_PER_USER: int = 60
    RATE_LIMIT_AUTH_USER_PER_HOUR: int = 1000

    # --- Anti-abuse ---
    # Accounts that never confirm their email get hard-deleted after this many
    # days by `auth_service.scripts.purge_unverified`. Set to 0 to disable
    # cleanup (not recommended in production).
    UNVERIFIED_TTL_DAYS: int = 7
    # YAML file (relative to this package) listing disposable email domains
    # to reject at /auth/register. Used by `osint_common.validators.email_addr`.
    DISPOSABLE_EMAIL_BLOCKLIST_PATH: str = "validators/disposable_emails.yaml"
    # If False, the email validator skips MX record checks (useful in tests).
    EMAIL_REQUIRE_MX: bool = True
    # When True, a non-empty value in the hidden register form honeypot field
    # returns 201 fake (silent accept) — the bot moves on, the DB stays clean.
    REGISTER_HONEYPOT_ENABLED: bool = True

    # --- SMTP ---
    SMTP_HOST: str = "mailhog"
    SMTP_PORT: int = 1025
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = False
    SMTP_FROM_EMAIL: str = "no-reply@osint-platform.local"
    SMTP_FROM_NAME: str = "OSINT Platform"

    # --- Have I Been Pwned (breach check) ---
    HIBP_API_ENABLED: bool = True
    HIBP_API_TIMEOUT_SECONDS: float = 3.0
    HIBP_FAIL_OPEN: bool = True

    # --- IAM service (inter-service callback for create-user) ---
    IAM_SERVICE_URL: str = "http://iam-service:8000"

    # --- Telemetry ---
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://jaeger:4317"
    PROMETHEUS_METRICS_PORT: int = 9100

    # --- CORS ---
    # NoDecode prevents pydantic-settings from JSON-parsing the CSV env var;
    # the `_split_cors` validator below does the real work.
    CORS_ALLOWED_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["https://localhost"]
    )

    # --- Feature flags ---
    FEATURE_MFA_ENFORCE_ON_ADMIN: bool = True
    FEATURE_MFA_ENFORCE_ON_ORG: bool = False
    # When True, EVERY successful password check triggers an email MFA
    # challenge — even for users who never explicitly enabled MFA. This is the
    # NIST AAL2-by-default posture the product brief calls for. Set to False
    # to fall back to "only users with `mfa_enabled=True` are challenged".
    FEATURE_MFA_REQUIRED_FOR_ALL: bool = True
    FEATURE_PASSKEYS_ENABLED: bool = False
    FEATURE_TOTP_ENABLED: bool = False

    # ----- Derived properties -----

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.AUTH_DB_USER}:{self.AUTH_DB_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.AUTH_DB_NAME}"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}"

    @property
    def field_master_key_bytes(self) -> bytes:
        return _decode_b64_key(self.FIELD_ENCRYPTION_MASTER_KEY, expected=32)

    @property
    def jwt_master_key_bytes(self) -> bytes:
        return _decode_b64_key(self.JWT_MASTER_KEY, expected=32)

    @property
    def inter_service_secret_bytes(self) -> bytes:
        # 64-byte HMAC secret recommended; we accept any non-empty length ≥32
        raw = _decode_b64_lenient(self.INTER_SERVICE_HMAC_SECRET)
        if len(raw) < 32:
            raise ValueError("INTER_SERVICE_HMAC_SECRET must decode to ≥32 bytes")
        return raw

    # ----- Validators -----

    @field_validator("CORS_ALLOWED_ORIGINS", mode="before")
    @classmethod
    def _split_cors(cls, v: object) -> object:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    @model_validator(mode="after")
    def _enforce_prod_safety(self) -> Settings:
        """Hard refusal of unsafe combinations in production (ASVS V13.2 / API8)."""
        if self.ENV is Environment.PRODUCTION:
            if self.DEBUG:
                raise ValueError("DEBUG=true is forbidden when ENV=production")
            if self.ENABLE_DOCS:
                raise ValueError("ENABLE_DOCS=true is forbidden when ENV=production")
            if any(o.startswith("http://") for o in self.CORS_ALLOWED_ORIGINS):
                raise ValueError("CORS_ALLOWED_ORIGINS may not contain http:// in production")
        return self


def _decode_b64_lenient(value: str) -> bytes:
    """Decode urlsafe base64, padding if needed."""
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except Exception as e:  # noqa: BLE001
        raise ValueError("not a valid base64 value") from e


def _decode_b64_key(value: str, *, expected: int) -> bytes:
    raw = _decode_b64_lenient(value)
    if len(raw) != expected:
        raise ValueError(f"key must decode to exactly {expected} bytes, got {len(raw)}")
    return raw


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings instance — read once per process."""
    return Settings()  # type: ignore[call-arg]
