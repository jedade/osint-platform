"""Role + Permission DTOs."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict


class PermissionDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    id: UUID
    slug: str
    category: str
    description: str


class RoleDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    id: UUID
    slug: str
    name: str
    description: str | None = None
    is_system: bool
    organization_id: UUID | None = None
    permissions: list[str] = []
