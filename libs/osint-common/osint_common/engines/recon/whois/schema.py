"""Pydantic schema for the recon.whois engine output."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class WhoisOutput(BaseModel):
    """Engine-level result for recon.whois.

    Every registry field is optional on purpose: a domain may be unregistered,
    the RDAP/WHOIS server may be unreachable, or the registrant identity may be
    redacted for privacy (GDPR / registrar privacy services). In each of these
    cases the relevant field is ``None`` / empty and the ``available`` /
    ``privacy_protected`` flags (plus ``notes``) explain why — the engine never
    raises on a lookup failure.
    """

    model_config = ConfigDict(extra="forbid")

    target: str
    # True when the registry returned a record for the domain. False = domain
    # not found OR the RDAP server was unreachable (see `notes`).
    available: bool
    # True when the registrant identity is redacted (GDPR / registrar privacy).
    privacy_protected: bool

    registrar: str | None = None
    registrant: str | None = None
    created_at: datetime | None = None
    expires_at: datetime | None = None
    updated_at: datetime | None = None
    nameservers: list[str] = Field(default_factory=list)
    # EPP/domain status codes, e.g. "client transfer prohibited".
    status_codes: list[str] = Field(default_factory=list)

    queried_at: datetime
    # Tool slug that produced the record (e.g. "rdap").
    source: str
    # Human-readable reasons a field is missing (timeout, 404, redacted…).
    notes: list[str] = Field(default_factory=list)
