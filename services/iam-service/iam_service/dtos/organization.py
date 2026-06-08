"""Organization DTOs."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


_OrgType = Literal["personal", "company", "team", "association", "nonprofit", "government"]
_OrgSize = Literal["1", "2-10", "11-50", "51-200", "201-1000", "1001+"]


class OrganizationDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    name: str
    slug: str
    legal_name: str | None = None
    type: str
    industry: str | None = None
    size: str | None = None
    country: str | None = None
    legal_identifier: str | None = None
    vat_number: str | None = None
    address_line1: str | None = None
    address_line2: str | None = None
    postal_code: str | None = None
    city: str | None = None
    website: str | None = None
    description: str | None = None
    plan: str
    max_members: int
    max_assets: int
    data_region: str | None = None
    requires_mfa: bool
    created_at: datetime
    updated_at: datetime


class OrganizationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    type: _OrgType = "company"
    legal_name: str | None = Field(None, max_length=255)
    industry: str | None = Field(None, max_length=64)
    size: _OrgSize | None = None
    country: str | None = Field(None, min_length=2, max_length=2)
    website: str | None = Field(None, max_length=255)
    description: str | None = Field(None, max_length=2000)


class OrganizationUpdateRequest(BaseModel):
    """Partial update. Forbidden fields (plan, max_*, requires_mfa) are managed
    via separate dedicated endpoints (billing, security policies).
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=1, max_length=120)
    legal_name: str | None = Field(None, max_length=255)
    industry: str | None = Field(None, max_length=64)
    size: _OrgSize | None = None
    country: str | None = Field(None, min_length=2, max_length=2)
    legal_identifier: str | None = Field(None, max_length=64)
    vat_number: str | None = Field(None, max_length=32)
    address_line1: str | None = Field(None, max_length=255)
    address_line2: str | None = Field(None, max_length=255)
    postal_code: str | None = Field(None, max_length=32)
    city: str | None = Field(None, max_length=120)
    website: str | None = Field(None, max_length=255)
    description: str | None = Field(None, max_length=2000)
