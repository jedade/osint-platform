"""Pydantic DTOs. Every model uses `extra='forbid'` to prevent mass assignment (API3)."""

from auth_service.dtos.login import (
    LoginRequest,
    LoginSuccessResponse,
    MFAChallengeResponse,
)
from auth_service.dtos.mfa import MFAVerifyRequest
from auth_service.dtos.password import (
    PasswordResetConfirmRequest,
    PasswordResetRequestRequest,
)
from auth_service.dtos.refresh import RefreshRequest, RefreshResponse
from auth_service.dtos.register import RegisterRequest, RegisterResponse
from auth_service.dtos.responses import ErrorEnvelope, ErrorPayload

__all__ = [
    "ErrorEnvelope",
    "ErrorPayload",
    "LoginRequest",
    "LoginSuccessResponse",
    "MFAChallengeResponse",
    "MFAVerifyRequest",
    "PasswordResetConfirmRequest",
    "PasswordResetRequestRequest",
    "RefreshRequest",
    "RefreshResponse",
    "RegisterRequest",
    "RegisterResponse",
]
