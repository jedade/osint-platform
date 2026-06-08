"""Repositories — pure data access. NO business rules here.

Every repository takes an `AsyncSession` and exposes coarse query methods.
The session lifecycle is owned by the caller (FastAPI dependency).
"""

from auth_service.repositories.active_sessions import ActiveSessionRepository
from auth_service.repositories.credentials import CredentialsRepository
from auth_service.repositories.email_verifications import EmailVerificationRepository
from auth_service.repositories.jwt_keys import JWTKeyRepository
from auth_service.repositories.login_attempts import LoginAttemptRepository
from auth_service.repositories.mfa_challenges import MFAChallengeRepository
from auth_service.repositories.outbox import OutboxRepository
from auth_service.repositories.password_resets import PasswordResetRepository
from auth_service.repositories.refresh_tokens import RefreshTokenRepository

__all__ = [
    "ActiveSessionRepository",
    "CredentialsRepository",
    "EmailVerificationRepository",
    "JWTKeyRepository",
    "LoginAttemptRepository",
    "MFAChallengeRepository",
    "OutboxRepository",
    "PasswordResetRepository",
    "RefreshTokenRepository",
]
