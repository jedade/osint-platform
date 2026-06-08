"""Password reset DTOs."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr


class PasswordResetRequestRequest(BaseModel):
    """Initiate a password reset. ALWAYS returns 200 regardless of email existence."""

    model_config = ConfigDict(extra="forbid")
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(..., min_length=20, max_length=128)
    new_password: SecretStr = Field(..., min_length=12, max_length=128)
