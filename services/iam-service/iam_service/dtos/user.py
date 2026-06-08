"""User DTOs with field-level access control (BOPLA — API3)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserPublicDTO(BaseModel):
    """Visible to anyone who shares an org with the user."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    full_name: str
    avatar_url: str | None = None


class UserSelfDTO(UserPublicDTO):
    """Visible to the user themselves."""

    email: EmailStr
    phone: str | None = None
    locale: str
    timezone: str
    last_active_at: datetime | None = None


class UserAdminDTO(UserSelfDTO):
    """Visible only to platform admins."""

    is_platform_admin: bool
    status: str
    created_at: datetime
    deleted_at: datetime | None = None


class UserUpdateRequest(BaseModel):
    """Self-service profile edit. NOTE: is_platform_admin / status are NOT here
    (mass-assignment guard — API3). They can only be changed by platform admins
    via a separate, audited endpoint.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"full_name": "Alice Tester", "locale": "fr", "timezone": "Europe/Paris"}
            ]
        },
    )

    full_name: str | None = Field(None, min_length=1, max_length=120)
    avatar_url: str | None = Field(None, max_length=500)
    phone: str | None = Field(None, max_length=32)
    locale: str | None = Field(None, max_length=8)
    timezone: str | None = Field(None, max_length=64)


class MeOrgContextDTO(BaseModel):
    """Active-org context returned alongside the user profile in `GET /me`."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str
    slug: str
    role_slug: str
    permissions: list[str]
    policy_signed: bool
    policy_version: str | None = None
    needs_resign: bool = False


class MeResponseDTO(BaseModel):
    """Aggregated post-login context: user profile + active organization.

    The SPA calls this once after login/MFA and stores the result in the auth
    store so every screen has access to `activeOrgId`, role and permissions
    without re-decoding the JWT.
    """

    model_config = ConfigDict(extra="forbid")

    user: UserSelfDTO
    is_platform_admin: bool
    active_organization: MeOrgContextDTO | None = None
    available_organization_ids: list[UUID] = Field(default_factory=list)
