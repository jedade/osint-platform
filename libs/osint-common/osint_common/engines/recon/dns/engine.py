"""recon.dns engine — aggregates per-resolver records and parses TXT semantics.

Concordance map
---------------
For every (type, value) pair observed across all resolvers, we record which
tool slugs returned it. Downstream confidence scoring promotes a record to
"high" when len(concordance[key]) >= 2 — but that policy lives outside this
module; the engine only emits the raw evidence.

TXT parsing
-----------
We classify TXT records into SPF / DKIM / DMARC / MTA-STS / other and pull
out the fields actually consumed by reporting:

- SPF: include mechanisms + the bare mechanisms (`mx`, `a`, `all` modes).
- DMARC: p, sp, rua, ruf, adkim, aspf, pct.
- DKIM: classified-only; selector-bound parsing belongs in a dedicated tool.
- MTA-STS: classified-only.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, ClassVar

from osint_common.engines.base import (
    EngineOutput,
    TargetRef,
    TargetType,
    Tool,
    ToolResult,
)

from .schema import DnsOutput, DnsRecord, TxtParsed
from .tools import CloudflareDohTool, GoogleDohTool


class DnsEngine:
    family: ClassVar[str] = "recon"
    slug: ClassVar[str] = "dns"
    name: ClassVar[str] = "DNS Records"
    description: ClassVar[str] = (
        "Passive DNS enumeration via multiple DoH resolvers (Cloudflare + Google) "
        "with cross-resolver concordance and TXT semantic parsing."
    )
    version: ClassVar[str] = "1.0.0"
    target_types: ClassVar[frozenset[TargetType]] = frozenset({TargetType.DOMAIN})
    output_schema: ClassVar[type[DnsOutput]] = DnsOutput
    tools: ClassVar[tuple[type[Tool], ...]] = (CloudflareDohTool, GoogleDohTool)
    requires_at_least: ClassVar[int] = 1
    timeout_seconds: ClassVar[float] = 30.0

    async def normalize(
        self, tool_results: list[ToolResult], target: TargetRef
    ) -> EngineOutput:
        # (type, normalized_value_lower) -> list[tool_slug]
        concordance_raw: dict[tuple[str, str], list[str]] = {}
        # (type, normalized_value_lower) -> canonical (type, value, ttl)
        canonical: dict[tuple[str, str], dict[str, Any]] = {}
        resolvers_used: list[str] = []

        for tr in tool_results:
            # Each tool's metadata carries no slug; we recover it from the
            # raw_sources entries which were tagged at fetch time.
            slug = tr.raw_sources[0].tool_slug if tr.raw_sources else "unknown"
            if slug not in resolvers_used:
                resolvers_used.append(slug)
            for rec in tr.normalized.get("records", []):
                rtype = rec["type"]
                rvalue = rec["value"]
                key = (rtype, rvalue.lower())
                concordance_raw.setdefault(key, [])
                if slug not in concordance_raw[key]:
                    concordance_raw[key].append(slug)
                # Keep first-seen canonical form + smallest TTL (more cautious).
                existing = canonical.get(key)
                if existing is None:
                    canonical[key] = {
                        "type": rtype,
                        "value": rvalue,
                        "ttl": rec.get("ttl"),
                    }
                else:
                    new_ttl = rec.get("ttl")
                    if new_ttl is not None and (
                        existing["ttl"] is None or new_ttl < existing["ttl"]
                    ):
                        existing["ttl"] = new_ttl

        records = [DnsRecord(**r) for r in canonical.values()]
        txt_analysis = [
            _parse_txt(r.value) for r in records if r.type == "TXT"
        ]

        concordance = {
            f"{rtype}:{rvalue}": slugs
            for (rtype, rvalue), slugs in concordance_raw.items()
        }

        per_tool_attribution: dict[str, list[str]] = {
            key: list(slugs) for key, slugs in concordance.items()
        }

        data = DnsOutput(
            target=target.value,
            records=records,
            txt_analysis=txt_analysis,
            queried_at=datetime.now(timezone.utc),
            resolvers_used=resolvers_used,
            concordance=concordance,
        )
        return EngineOutput(data=data, per_tool_attribution=per_tool_attribution)


# ---------------------------------------------------------------------------
# TXT classification + parsing
# ---------------------------------------------------------------------------
def _parse_txt(raw: str) -> TxtParsed:
    lowered = raw.lower().strip()
    if lowered.startswith("v=spf1"):
        return TxtParsed(kind="spf", raw=raw, parsed=_parse_spf(raw))
    if lowered.startswith("v=dmarc1"):
        return TxtParsed(kind="dmarc", raw=raw, parsed=_parse_dmarc(raw))
    if lowered.startswith("v=dkim1"):
        return TxtParsed(kind="dkim", raw=raw, parsed={})
    if lowered.startswith("v=stsv1"):
        return TxtParsed(kind="mta_sts", raw=raw, parsed={})
    return TxtParsed(kind="other", raw=raw, parsed={})


def _parse_spf(raw: str) -> dict[str, Any]:
    """Extract include: domains and the mechanism list.

    A minimal parser — full SPF macro expansion is out of scope here; we just
    surface what humans look at first (includes, all-mode, redirect=).
    """
    parts = raw.split()
    includes: list[str] = []
    mechanisms: list[str] = []
    redirect: str | None = None
    all_mode: str | None = None
    for token in parts[1:]:
        t = token.strip()
        if not t:
            continue
        if t.lower().startswith("include:"):
            includes.append(t.split(":", 1)[1])
            mechanisms.append("include")
        elif t.lower().startswith("redirect="):
            redirect = t.split("=", 1)[1]
        elif t.lower().endswith("all"):
            all_mode = t  # "+all", "-all", "~all", "?all"
            mechanisms.append("all")
        else:
            # bare mechanism keyword (mx, a, ip4:, ip6:, exists:, ptr, exp=)
            mechanisms.append(t.split(":", 1)[0].lstrip("+-~?").lower())
    out: dict[str, Any] = {
        "includes": includes,
        "mechanisms": mechanisms,
    }
    if redirect is not None:
        out["redirect"] = redirect
    if all_mode is not None:
        out["all"] = all_mode
    return out


_DMARC_FIELDS = {"p", "sp", "rua", "ruf", "adkim", "aspf", "pct"}


def _parse_dmarc(raw: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for token in raw.split(";"):
        kv = token.strip()
        if "=" not in kv:
            continue
        k, v = kv.split("=", 1)
        k = k.strip().lower()
        if k in _DMARC_FIELDS:
            out[k] = v.strip()
    return out


__all__ = ["DnsEngine"]
