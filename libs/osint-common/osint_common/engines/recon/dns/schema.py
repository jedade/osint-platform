"""Pydantic schema for the recon.dns engine output."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

DnsRecordType = Literal["A", "AAAA", "MX", "NS", "TXT", "CNAME", "SOA", "CAA"]
TxtKind = Literal["spf", "dkim", "dmarc", "mta_sts", "other"]


class DnsRecord(BaseModel):
    """One canonicalized DNS record."""

    model_config = ConfigDict(extra="forbid")

    type: DnsRecordType
    value: str
    ttl: int | None = None


class TxtParsed(BaseModel):
    """A TXT record classified + parsed into structured sub-fields where known."""

    model_config = ConfigDict(extra="forbid")

    kind: TxtKind
    raw: str
    parsed: dict[str, Any] = Field(default_factory=dict)


class DnsOutput(BaseModel):
    """Engine-level result for recon.dns."""

    model_config = ConfigDict(extra="forbid")

    target: str
    records: list[DnsRecord]
    txt_analysis: list[TxtParsed]
    queried_at: datetime
    resolvers_used: list[str]
    # concordance key is "{type}:{value}" — value lowercased; list contains
    # the tool slugs (resolvers) that returned this record.
    concordance: dict[str, list[str]]
