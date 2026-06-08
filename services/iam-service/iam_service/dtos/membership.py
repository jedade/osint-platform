"""Membership DTOs."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class MembershipDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    organization_id: UUID
    user_id: UUID
    role_id: UUID
    role_slug: str | None = None
    joined_at: datetime


class RoleAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role_id: UUID
