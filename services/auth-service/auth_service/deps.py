"""FastAPI dependency-injection providers.

Each provider returns a request-scoped service. Tests can override these via
FastAPI's `app.dependency_overrides`.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends, Request
from passlib.context import CryptContext
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service.clients.iam_client import IAMClient
from auth_service.config import Settings, get_settings
from auth_service.db.session import get_session
from auth_service.domain.email_verification_service import EmailVerificationService
from auth_service.domain.hibp_breach_checker import HIBPBreachChecker
from auth_service.domain.jti_blacklist import JTIBlacklist
from auth_service.domain.jwt_service import JWTService
from auth_service.domain.lockout_service import LockoutService
from auth_service.domain.login_service import LoginService
from auth_service.domain.mfa_service import MFAService
from auth_service.domain.password_reset_service import PasswordResetService
from auth_service.domain.password_service import PasswordService, build_pwd_context
from auth_service.domain.rate_limiter import RateLimiter
from auth_service.domain.registration_service import RegistrationService
from auth_service.domain.session_service import SessionService
from auth_service.email.sender import EmailSender
from auth_service.repositories.active_sessions import ActiveSessionRepository
from auth_service.repositories.credentials import CredentialsRepository
from auth_service.repositories.email_verifications import EmailVerificationRepository
from auth_service.repositories.jwt_keys import JWTKeyRepository
from auth_service.repositories.login_attempts import LoginAttemptRepository
from auth_service.repositories.mfa_challenges import MFAChallengeRepository
from auth_service.repositories.outbox import OutboxRepository
from auth_service.repositories.password_resets import PasswordResetRepository
from auth_service.repositories.refresh_tokens import RefreshTokenRepository

# ---------------------------------------------------------------------------
# App-scoped singletons (attached on app.state in main.py)
# ---------------------------------------------------------------------------

def get_redis(request: Request) -> Redis:
    return request.app.state.redis


def get_pwd_context(request: Request) -> CryptContext:
    return request.app.state.pwd_context


def get_email_sender(request: Request) -> EmailSender:
    return request.app.state.email_sender


def get_breach_checker(request: Request) -> HIBPBreachChecker:
    return request.app.state.breach_checker


def get_iam_client(request: Request) -> IAMClient:
    return request.app.state.iam_client


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]


# ---------------------------------------------------------------------------
# Repository providers
# ---------------------------------------------------------------------------

def get_creds_repo(s: SessionDep) -> CredentialsRepository:
    return CredentialsRepository(s)


def get_refresh_repo(s: SessionDep) -> RefreshTokenRepository:
    return RefreshTokenRepository(s)


def get_mfa_repo(s: SessionDep) -> MFAChallengeRepository:
    return MFAChallengeRepository(s)


def get_email_verif_repo(s: SessionDep) -> EmailVerificationRepository:
    return EmailVerificationRepository(s)


def get_password_reset_repo(s: SessionDep) -> PasswordResetRepository:
    return PasswordResetRepository(s)


def get_login_attempt_repo(s: SessionDep) -> LoginAttemptRepository:
    return LoginAttemptRepository(s)


def get_active_session_repo(s: SessionDep) -> ActiveSessionRepository:
    return ActiveSessionRepository(s)


def get_jwt_keys_repo(s: SessionDep) -> JWTKeyRepository:
    return JWTKeyRepository(s)


def get_outbox_repo(s: SessionDep) -> OutboxRepository:
    return OutboxRepository(s)


# ---------------------------------------------------------------------------
# Domain service providers
# ---------------------------------------------------------------------------

def get_password_service(
    pwd_context: Annotated[CryptContext, Depends(get_pwd_context)],
) -> PasswordService:
    return PasswordService(pwd_context=pwd_context)


def get_jwt_service(
    settings: SettingsDep,
    keys_repo: Annotated[JWTKeyRepository, Depends(get_jwt_keys_repo)],
) -> JWTService:
    return JWTService(settings=settings, keys_repo=keys_repo)


def get_jti_blacklist(redis: RedisDep) -> JTIBlacklist:
    return JTIBlacklist(redis=redis)


def get_rate_limiter(redis: RedisDep) -> RateLimiter:
    return RateLimiter(redis=redis)


def get_lockout_service(settings: SettingsDep) -> LockoutService:
    return LockoutService(settings=settings)


def get_mfa_service(
    settings: SettingsDep,
    repo: Annotated[MFAChallengeRepository, Depends(get_mfa_repo)],
) -> MFAService:
    return MFAService(settings=settings, repo=repo)


def get_session_service(
    settings: SettingsDep,
    refresh_repo: Annotated[RefreshTokenRepository, Depends(get_refresh_repo)],
    session_repo: Annotated[ActiveSessionRepository, Depends(get_active_session_repo)],
) -> SessionService:
    return SessionService(
        settings=settings, refresh_repo=refresh_repo, session_repo=session_repo
    )


def get_registration_service(
    settings: SettingsDep,
    creds_repo: Annotated[CredentialsRepository, Depends(get_creds_repo)],
    verif_repo: Annotated[EmailVerificationRepository, Depends(get_email_verif_repo)],
    outbox_repo: Annotated[OutboxRepository, Depends(get_outbox_repo)],
    pwd_service: Annotated[PasswordService, Depends(get_password_service)],
    breach_checker: Annotated[HIBPBreachChecker, Depends(get_breach_checker)],
) -> RegistrationService:
    return RegistrationService(
        settings=settings,
        creds_repo=creds_repo,
        email_verif_repo=verif_repo,
        outbox_repo=outbox_repo,
        pwd_service=pwd_service,
        breach_checker=breach_checker,
    )


def get_login_service(
    settings: SettingsDep,
    creds_repo: Annotated[CredentialsRepository, Depends(get_creds_repo)],
    login_repo: Annotated[LoginAttemptRepository, Depends(get_login_attempt_repo)],
    outbox_repo: Annotated[OutboxRepository, Depends(get_outbox_repo)],
    pwd_service: Annotated[PasswordService, Depends(get_password_service)],
    lockout_service: Annotated[LockoutService, Depends(get_lockout_service)],
    mfa_service: Annotated[MFAService, Depends(get_mfa_service)],
) -> LoginService:
    return LoginService(
        settings=settings,
        creds_repo=creds_repo,
        login_repo=login_repo,
        outbox_repo=outbox_repo,
        pwd_service=pwd_service,
        lockout_service=lockout_service,
        mfa_service=mfa_service,
    )


def get_email_verification_service(
    settings: SettingsDep,
    creds_repo: Annotated[CredentialsRepository, Depends(get_creds_repo)],
    verif_repo: Annotated[EmailVerificationRepository, Depends(get_email_verif_repo)],
    outbox_repo: Annotated[OutboxRepository, Depends(get_outbox_repo)],
) -> EmailVerificationService:
    return EmailVerificationService(
        settings=settings,
        creds_repo=creds_repo,
        verif_repo=verif_repo,
        outbox_repo=outbox_repo,
    )


def get_password_reset_service(
    settings: SettingsDep,
    creds_repo: Annotated[CredentialsRepository, Depends(get_creds_repo)],
    reset_repo: Annotated[PasswordResetRepository, Depends(get_password_reset_repo)],
    outbox_repo: Annotated[OutboxRepository, Depends(get_outbox_repo)],
    pwd_service: Annotated[PasswordService, Depends(get_password_service)],
    session_service: Annotated[SessionService, Depends(get_session_service)],
    breach_checker: Annotated[HIBPBreachChecker, Depends(get_breach_checker)],
) -> PasswordResetService:
    return PasswordResetService(
        settings=settings,
        creds_repo=creds_repo,
        reset_repo=reset_repo,
        outbox_repo=outbox_repo,
        pwd_service=pwd_service,
        session_service=session_service,
        breach_checker=breach_checker,
    )


# ---------------------------------------------------------------------------
# Misc helpers
# ---------------------------------------------------------------------------

def client_ip(request: Request) -> str:
    """Best-effort IP extraction. Trusts the X-Forwarded-For header set by Caddy.

    NOTE: The api-gateway in front of us is trusted; for direct exposure, set
    Uvicorn's `--proxy-headers` and `--forwarded-allow-ips`.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "0.0.0.0"


def user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")


async def db_commit(session: AsyncSession) -> AsyncGenerator[None, None]:
    """Wrap a handler in `Depends(db_commit)` to auto-commit on success."""
    try:
        yield
        await session.commit()
    except Exception:
        await session.rollback()
        raise


# Re-export for convenience
__all__ = [
    "SessionDep",
    "SettingsDep",
    "RedisDep",
    "client_ip",
    "user_agent",
    "get_creds_repo",
    "get_email_sender",
    "get_email_verification_service",
    "get_jti_blacklist",
    "get_jwt_keys_repo",
    "get_jwt_service",
    "get_login_service",
    "get_mfa_service",
    "get_password_reset_service",
    "get_password_service",
    "get_pwd_context",
    "get_rate_limiter",
    "get_redis",
    "get_registration_service",
    "get_session_service",
    "build_pwd_context",
]
