"""Register endpoint DTOs."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr


class RegisterRequest(BaseModel):
    """User self-registration payload.

    Validation:
    - email: RFC 5322 + format checks (deliverability done at sign-up step).
    - password: min 12, max 128 (NIST §5.1.1.2). Full policy enforced server-side.
    - full_name: human display name, length-bounded to avoid abusive payloads.
    - organization_name: optional; when present, creates a custom-named org.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "email": "alice@example.com",
                    "password": "c0rrect-horse-battery-staple",
                    "full_name": "Alice Tester",
                    "organization_name": "Acme Security",
                }
            ]
        },
    )

    email: EmailStr = Field(
        ...,
        description="User email address (case-insensitive).",
        examples=["alice@example.com"],
    )
    password: SecretStr = Field(
        ...,
        min_length=12,
        max_length=128,
        description="Password. Minimum 12 characters. Checked against breach corpora.",
    )
    full_name: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description="Display name shown to other org members.",
    )
    organization_name: str | None = Field(
        None,
        max_length=120,
        description="Optional org name. If omitted, a personal org is created.",
    )

    # Hidden anti-bot field. The SPA renders an off-screen <input> with this
    # name and `autocomplete="off"`. A real user never fills it; naive form-
    # filling bots do. When non-empty (and the feature flag is on) the route
    # silently returns 201 with a synthetic user_id so the attacker thinks
    # they succeeded and moves on. Length cap protects against payloads.
    company_url: str | None = Field(
        None,
        max_length=255,
        description="Honeypot field — leave empty.",
        json_schema_extra={"x-honeypot": True},
    )


class RegisterResponse(BaseModel):
    """Successful registration response. Does NOT include any token."""

    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    message: str = "Registration successful. Please check your email to verify your account."
