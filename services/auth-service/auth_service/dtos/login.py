"""Login endpoint DTOs."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "email": "alice@example.com",
                    "password": "c0rrect-horse-battery-staple",
                    "device_fingerprint": "browser-chrome-fingerprint-hash",
                }
            ]
        },
    )

    email: EmailStr = Field(..., description="User email (case-insensitive).")
    password: SecretStr = Field(..., min_length=1, max_length=128)
    device_fingerprint: str | None = Field(
        None,
        max_length=128,
        description="Optional device fingerprint for session binding (ASVS V7.1).",
    )
    device_label: str | None = Field(
        None,
        max_length=255,
        description="Optional human-readable device name shown in active sessions.",
    )


class LoginSuccessResponse(BaseModel):
    """Returned when login completes without MFA (AAL1) OR after MFA verify (AAL2)."""

    model_config = ConfigDict(extra="forbid")

    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    access_expires_in: int = Field(..., description="Seconds until access token expires.")
    refresh_expires_in: int = Field(..., description="Seconds until refresh token expires.")
    aal: str = Field(..., description="Authentication Assurance Level reached.")
    session_id: UUID


class MFAChallengeResponse(BaseModel):
    """Returned (HTTP 202) when MFA is required."""

    model_config = ConfigDict(extra="forbid")

    mfa_required: bool = True
    mfa_token: str = Field(
        ...,
        description="Short-lived JWT (10 min). Pass it to /auth/mfa/verify with the code.",
    )
    expires_in: int = Field(..., description="Seconds until mfa_token expires.")
    method: str = Field("email", description="MFA method to use ('email', 'totp' in Phase 3).")
