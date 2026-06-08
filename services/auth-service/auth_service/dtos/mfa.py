"""MFA verify DTO."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class MFAVerifyRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"mfa_token": "<JWT from /auth/login>", "code": "123456"}]
        },
    )

    mfa_token: str = Field(..., description="Short-lived JWT returned by /auth/login.")
    code: str = Field(
        ...,
        min_length=4,
        max_length=12,
        pattern=r"^[0-9]+$",
        description="Numeric MFA code (6 digits in Phase 1).",
    )
