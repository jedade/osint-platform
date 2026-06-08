"""Inventory DTOs — derived assets per target (latest DNS scan)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AssetIPDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str
    version: int
    ttl: int | None = None


class AssetMxDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str
    priority: int | None = None
    raw: str = ""


class AssetNsDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str
    ttl: int | None = None


class AssetCnameDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str
    ttl: int | None = None


class AssetTxtDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str
    raw: str
    parsed: dict


class AssetSubdomainDTO(BaseModel):
    """A discovered subdomain + the tool slugs that confirmed it.
    `len(sources) >= 2` is the deterministic high-confidence threshold."""

    model_config = ConfigDict(extra="forbid")
    value: str
    sources: list[str] = []
    wildcard: bool = False


class AssetWhoisDTO(BaseModel):
    """WHOIS/RDAP registration facts for the target. `available=False` means
    the domain was not found or the registry was unreachable;
    `privacy_protected=True` means the registrant identity is redacted."""

    model_config = ConfigDict(extra="forbid")
    available: bool
    privacy_protected: bool
    registrar: str | None = None
    registrant: str | None = None
    created_at: str | None = None
    expires_at: str | None = None
    updated_at: str | None = None
    nameservers: list[str] = []
    status_codes: list[str] = []


class TargetAssetsDTO(BaseModel):
    """All assets discovered for ONE target across every engine that has
    run successfully against it. Empty fields are valid (no record / no
    matching engine yet)."""

    model_config = ConfigDict(extra="forbid")
    target_id: UUID
    target_value: str
    target_type: str
    last_scan_id: UUID | None = None
    last_scan_at: datetime | None = None
    # Engine slugs whose latest run contributed data to this DTO. Lets the
    # SPA show "Subdomains: not scanned yet" vs "Subdomains: 0 found".
    contributing_engines: list[str] = []
    ips: list[AssetIPDTO]
    mail_servers: list[AssetMxDTO]
    name_servers: list[AssetNsDTO]
    aliases: list[AssetCnameDTO]
    txt_records: list[AssetTxtDTO]
    subdomains: list[AssetSubdomainDTO] = []
    whois: AssetWhoisDTO | None = None


class InventoryDTO(BaseModel):
    """All targets' assets in one shot — powers /inventory + /graph pages."""

    model_config = ConfigDict(extra="forbid")
    targets: list[TargetAssetsDTO]
