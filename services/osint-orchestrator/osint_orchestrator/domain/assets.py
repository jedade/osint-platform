"""Asset derivation — turns engine outputs into a structured inventory.

Standardized engine-integration pattern
---------------------------------------
Each engine declares a function `enrich_<engine_slug>(derived, output)` in
the `_ENGINE_HANDLERS` map below. That function mutates the `DerivedAssets`
container with whatever asset categories make sense for the engine's output.

To wire a NEW engine into the inventory + graph, the contributor just:
  1. Adds asset dataclasses if the engine produces a new kind (subdomain,
     ssl_cert, open_port…).
  2. Writes a small `_handle_<slug>(derived, output)` function.
  3. Registers it in `_ENGINE_HANDLERS`.

That's it — Inventory page, Graph page, and TargetDetail all read the same
`DerivedAssets` shape and automatically pick up the new category.

Why server-side?
- The mapping must stay consistent across the SPA, the rapport IA citations,
  and any future CSV export. One Python function is the single source of
  truth — no client-side re-implementation drift.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID


# ---------------------------------------------------------------------------
# Asset dataclasses — one per category of thing we can show in the inventory
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class AssetIP:
    value: str  # "104.21.48.21"
    version: int  # 4 or 6
    ttl: int | None = None


@dataclass(slots=True)
class AssetMailServer:
    value: str  # "aspmx.l.google.com"
    priority: int | None = None
    raw: str = ""  # full MX line as returned by the resolver


@dataclass(slots=True)
class AssetNameServer:
    value: str  # "ns1.cloudflare.com"
    ttl: int | None = None


@dataclass(slots=True)
class AssetAlias:
    """CNAME — one record points to another name."""

    value: str  # target of the CNAME
    ttl: int | None = None


@dataclass(slots=True)
class AssetTxtRecord:
    kind: str  # "spf" | "dmarc" | "dkim" | "mta_sts" | "other"
    raw: str
    parsed: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class AssetSubdomain:
    value: str  # "staging-old.acme.com"
    sources: list[str] = field(default_factory=list)  # tool slugs that confirmed it
    wildcard: bool = False  # value starts with "*."


@dataclass(slots=True)
class AssetWhois:
    """Registration (WHOIS/RDAP) facts for the target domain. Single record
    per target (not a list). Dates are kept as ISO strings (raw from the
    engine output) so the SPA formats them; ``None`` means "not available"
    (domain not found, server down, or redacted)."""

    available: bool
    privacy_protected: bool
    registrar: str | None = None
    registrant: str | None = None
    created_at: str | None = None
    expires_at: str | None = None
    updated_at: str | None = None
    nameservers: list[str] = field(default_factory=list)
    status_codes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DerivedAssets:
    target_id: UUID
    target_value: str
    target_type: str
    # When the most recent scan was completed (across engines).
    last_scan_id: UUID | None = None
    last_scan_at: datetime | None = None
    # Asset buckets — each engine handler fills the ones it knows about.
    ips: list[AssetIP] = field(default_factory=list)
    mail_servers: list[AssetMailServer] = field(default_factory=list)
    name_servers: list[AssetNameServer] = field(default_factory=list)
    aliases: list[AssetAlias] = field(default_factory=list)
    txt_records: list[AssetTxtRecord] = field(default_factory=list)
    subdomains: list[AssetSubdomain] = field(default_factory=list)
    # Single WHOIS/RDAP record for the target (None until recon.whois runs).
    whois: AssetWhois | None = None
    # Tracks which engines actually contributed data to this inventory —
    # useful for the SPA to display "Subdomains: not scanned yet" when
    # the subdomains engine never ran.
    contributing_engines: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Per-engine enrichers — one function per engine slug
# ---------------------------------------------------------------------------
def _parse_mx(raw_value: str) -> tuple[int | None, str]:
    """Cloudflare/Google DoH returns `"10 aspmx.l.google.com"` for MX."""
    parts = raw_value.strip().split(None, 1)
    if len(parts) == 2 and parts[0].isdigit():
        return int(parts[0]), parts[1].rstrip(".")
    return None, raw_value.strip().rstrip(".")


def _handle_dns(derived: DerivedAssets, output: dict[str, Any]) -> None:
    """Map a DnsOutput dict onto DerivedAssets buckets (ips/mx/ns/cname/txt)."""
    records: list[dict[str, Any]] = output.get("records") or []
    seen_ips: set[str] = set()
    seen_mx: set[tuple[int | None, str]] = set()
    seen_ns: set[str] = set()
    seen_cname: set[str] = set()

    for rec in records:
        rtype = rec.get("type")
        rvalue = (rec.get("value") or "").strip()
        ttl = rec.get("ttl")
        if not rvalue:
            continue
        if rtype == "A" and rvalue not in seen_ips:
            seen_ips.add(rvalue)
            derived.ips.append(AssetIP(value=rvalue, version=4, ttl=ttl))
        elif rtype == "AAAA" and rvalue not in seen_ips:
            seen_ips.add(rvalue)
            derived.ips.append(AssetIP(value=rvalue, version=6, ttl=ttl))
        elif rtype == "MX":
            prio, host = _parse_mx(rvalue)
            key = (prio, host.lower())
            if key not in seen_mx:
                seen_mx.add(key)
                derived.mail_servers.append(
                    AssetMailServer(value=host, priority=prio, raw=rvalue),
                )
        elif rtype == "NS":
            host = rvalue.rstrip(".")
            if host.lower() not in seen_ns:
                seen_ns.add(host.lower())
                derived.name_servers.append(AssetNameServer(value=host, ttl=ttl))
        elif rtype == "CNAME":
            host = rvalue.rstrip(".")
            if host.lower() not in seen_cname:
                seen_cname.add(host.lower())
                derived.aliases.append(AssetAlias(value=host, ttl=ttl))

    # TXT analysis — keep only parsed kinds (spf/dmarc/dkim/mta_sts).
    for t in output.get("txt_analysis") or []:
        kind = t.get("kind", "other")
        if kind == "other":
            continue
        derived.txt_records.append(
            AssetTxtRecord(
                kind=kind,
                raw=t.get("raw", ""),
                parsed=t.get("parsed") or {},
            ),
        )

    # Stable ordering for UI.
    derived.mail_servers.sort(key=lambda m: (m.priority is None, m.priority or 0, m.value))
    derived.name_servers.sort(key=lambda n: n.value)
    derived.aliases.sort(key=lambda c: c.value)
    derived.ips.sort(key=lambda i: (i.version, i.value))


def _handle_subdomains(derived: DerivedAssets, output: dict[str, Any]) -> None:
    """Map a SubdomainsOutput dict onto DerivedAssets.subdomains.

    Preserves the per-subdomain source list (the concordance pattern) so the
    SPA can render confidence badges (1 source = single, ≥ 2 = confirmed).
    """
    seen: set[str] = set()
    for entry in output.get("subdomains") or []:
        value = (entry.get("value") or "").strip().lower().rstrip(".")
        if not value or value in seen:
            continue
        seen.add(value)
        sources = list(entry.get("sources") or [])
        derived.subdomains.append(
            AssetSubdomain(
                value=value,
                sources=sources,
                wildcard=value.startswith("*."),
            ),
        )
    # Order: wildcards last (visually unusual), then alpha.
    derived.subdomains.sort(key=lambda s: (s.wildcard, s.value))


def _handle_whois(derived: DerivedAssets, output: dict[str, Any]) -> None:
    """Map a WhoisOutput dict onto DerivedAssets.whois (single record).

    Dates arrive as ISO strings (the engine output is JSON-serialized); we keep
    them as-is so the SPA formats them. Missing/redacted fields stay ``None``.
    """
    nameservers = [
        ns.strip().lower().rstrip(".")
        for ns in (output.get("nameservers") or [])
        if isinstance(ns, str) and ns.strip()
    ]
    derived.whois = AssetWhois(
        available=bool(output.get("available", False)),
        privacy_protected=bool(output.get("privacy_protected", False)),
        registrar=output.get("registrar"),
        registrant=output.get("registrant"),
        created_at=output.get("created_at"),
        expires_at=output.get("expires_at"),
        updated_at=output.get("updated_at"),
        nameservers=sorted(set(nameservers)),
        status_codes=[str(s) for s in (output.get("status_codes") or []) if s],
    )


# Engine slug → enricher function. Extending the inventory to a new engine
# is a one-line registration here + the matching `_handle_<slug>` function
# above. No other layer (DTO, route, SPA) needs to change.
_ENGINE_HANDLERS: dict[str, Callable[[DerivedAssets, dict[str, Any]], None]] = {
    "dns": _handle_dns,
    "subdomains": _handle_subdomains,
    "whois": _handle_whois,
}


# ---------------------------------------------------------------------------
# Public entry point — the one function every caller uses
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class EngineRunPayload:
    """A normalized engine run that contributes to the inventory."""

    engine_slug: str
    output: dict[str, Any] | None


def derive_target_assets(
    *,
    target_id: UUID,
    target_value: str,
    target_type: str,
    runs: list[EngineRunPayload] | None = None,
    last_scan_id: UUID | None = None,
    last_scan_at: datetime | None = None,
    # Legacy single-output param kept for backward compat with existing
    # callers that only know about DNS. New callers should use `runs`.
    dns_output: dict[str, Any] | None = None,
) -> DerivedAssets:
    """Aggregate every engine's contribution into one DerivedAssets bag.

    Empty fields are fine — the SPA renders per-category empty states.
    Unknown engine slugs are silently skipped (forward-compat: a frontend
    talking to an older orchestrator should never crash).
    """
    out = DerivedAssets(
        target_id=target_id,
        target_value=target_value,
        target_type=target_type,
        last_scan_id=last_scan_id,
        last_scan_at=last_scan_at,
    )

    # Backward-compat path: caller passed `dns_output` directly.
    effective_runs: list[EngineRunPayload] = list(runs or [])
    if dns_output is not None and not any(r.engine_slug == "dns" for r in effective_runs):
        effective_runs.append(EngineRunPayload(engine_slug="dns", output=dns_output))

    for run in effective_runs:
        if not run.output:
            continue
        handler = _ENGINE_HANDLERS.get(run.engine_slug)
        if handler is None:
            continue
        handler(out, run.output)
        if run.engine_slug not in out.contributing_engines:
            out.contributing_engines.append(run.engine_slug)

    return out
