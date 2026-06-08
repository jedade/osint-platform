"""Shared helpers for DoH (DNS-over-HTTPS) tools.

Cloudflare and Google both speak the JSON DoH dialect originally defined by
Google (Status / Question / Answer fields), so the response decoding code is
identical — only the URL + Accept header differ.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from osint_common.engines.base import RawSource, ToolResult
from osint_common.engines.exceptions import ToolError

# Numeric record type -> textual name, per IANA.
RECORD_TYPES: tuple[tuple[int, str], ...] = (
    (1, "A"),
    (28, "AAAA"),
    (15, "MX"),
    (2, "NS"),
    (16, "TXT"),
    (5, "CNAME"),
    (6, "SOA"),
    (257, "CAA"),
)

_REQUEST_TIMEOUT = 10.0  # seconds, per single DoH query


def _canonicalize(record_type: str, data: str) -> str:
    """Lightweight canonicalization so concordance keys match across resolvers.

    DoH responses already arrive in mostly-canonical form, but TXT values
    sometimes ship surrounding quotes; MX/SOA can vary in whitespace.
    """
    v = data.strip()
    if record_type == "TXT":
        # Strip leading/trailing quote pairs while keeping the inner content.
        if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
            v = v[1:-1]
    if record_type in {"MX", "SOA", "CAA"}:
        v = " ".join(v.split())
    return v


async def fetch_doh(
    *,
    tool_slug: str,
    base_url: str,
    extra_headers: dict[str, str],
    domain: str,
    http: httpx.AsyncClient,
) -> ToolResult:
    """Query the eight record types against one DoH endpoint and normalize.

    Returns one `ToolResult` covering all record types. Per-type failures are
    appended to `soft_errors` instead of raising — a single resolver should
    still surface the records it CAN see.
    """
    started = datetime.now(timezone.utc)
    records: list[dict[str, Any]] = []
    raw_sources: list[RawSource] = []
    soft_errors: list[str] = []
    statuses: list[int] = []

    for type_num, type_name in RECORD_TYPES:
        url = f"{base_url}?name={domain}&type={type_name}"
        try:
            resp = await http.get(
                url, headers=extra_headers, timeout=_REQUEST_TIMEOUT
            )
        except httpx.HTTPError as e:
            soft_errors.append(f"{type_name}: http error: {e}")
            continue

        statuses.append(resp.status_code)
        if resp.status_code >= 500:
            soft_errors.append(f"{type_name}: HTTP {resp.status_code}")
            continue
        if resp.status_code != 200:
            soft_errors.append(f"{type_name}: HTTP {resp.status_code}")
            continue

        try:
            body = resp.json()
        except ValueError as e:
            soft_errors.append(f"{type_name}: json decode failed: {e}")
            continue

        raw_sources.append(
            RawSource(
                tool_slug=tool_slug,
                fetched_at=datetime.now(timezone.utc),
                content_type="application/dns-json",
                content=resp.content,
                citation_label=f"{tool_slug}#{type_name}",
            )
        )

        for answer in body.get("Answer", []) or []:
            data = answer.get("data")
            if not isinstance(data, str):
                continue
            # The Answer's numeric "type" is authoritative; only keep records
            # whose type matches the one we asked for (DoH can return CNAME
            # chains alongside A — those would otherwise pollute the A list).
            ans_type = answer.get("type")
            if ans_type != type_num:
                continue
            records.append(
                {
                    "type": type_name,
                    "value": _canonicalize(type_name, data),
                    "ttl": answer.get("TTL"),
                }
            )

    finished = datetime.now(timezone.utc)
    if not raw_sources and not records:
        # Every type errored; surface as a hard tool failure so the runner
        # marks this resolver as failed in `failed_tools`.
        raise ToolError(f"{tool_slug}: all queries failed: {'; '.join(soft_errors)}")

    return ToolResult(
        normalized={"records": records},
        raw_sources=raw_sources,
        tool_metadata={
            "fetched_at": started.isoformat(),
            "finished_at": finished.isoformat(),
            "latency_ms": int((finished - started).total_seconds() * 1000),
            "http_statuses": statuses,
        },
        soft_errors=soft_errors,
    )
