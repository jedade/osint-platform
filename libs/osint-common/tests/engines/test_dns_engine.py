"""recon.dns engine — integration-level tests with mocked DoH endpoints."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx
import pytest
import respx

from osint_common.engines import (
    ActiveScanAttemptError,
    EngineRunner,
    TargetRef,
    TargetType,
)
from osint_common.engines.recon.dns.engine import DnsEngine
from osint_common.engines.recon.dns.tools.cloudflare_doh import CloudflareDohTool

DOMAIN = "acme.com"


def _cloudflare_a_response() -> dict[str, Any]:
    return {
        "Status": 0,
        "Question": [{"name": "acme.com.", "type": 1}],
        "Answer": [
            {"name": "acme.com.", "type": 1, "TTL": 300, "data": "104.21.48.21"},
        ],
    }


def _google_a_response() -> dict[str, Any]:
    return {
        "Status": 0,
        "Question": [{"name": "acme.com.", "type": "A"}],
        "Answer": [
            {"name": "acme.com.", "type": 1, "TTL": 300, "data": "104.21.48.21"},
        ],
    }


def _empty_response(qtype: int | str) -> dict[str, Any]:
    return {"Status": 0, "Question": [{"name": "acme.com.", "type": qtype}], "Answer": []}


def _mount_full_resolver(
    router: respx.MockRouter,
    base_url: str,
    a_payload: dict[str, Any],
    *,
    status: int = 200,
) -> None:
    """For one base URL, answer A with `a_payload` and all others with empty Answer."""
    for type_name in ("A", "AAAA", "MX", "NS", "TXT", "CNAME", "SOA", "CAA"):
        payload = a_payload if type_name == "A" else _empty_response(type_name)
        router.get(
            url__regex=rf"{base_url}\?name={DOMAIN}&type={type_name}$"
        ).mock(return_value=httpx.Response(status, json=payload))


@dataclass
class _Ctx:
    http: httpx.AsyncClient
    redis: Any = None
    settings: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.settings is None:
            self.settings = {}


def _runner_factory(http: httpx.AsyncClient) -> EngineRunner:
    return EngineRunner(DnsEngine, ctx_factory=lambda: _Ctx(http=http))


@pytest.mark.asyncio
async def test_both_resolvers_succeed_yields_concordance_of_two() -> None:
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    async with respx.mock(assert_all_called=False) as router:
        _mount_full_resolver(
            router, "https://cloudflare-dns.com/dns-query", _cloudflare_a_response()
        )
        _mount_full_resolver(
            router, "https://dns.google/resolve", _google_a_response()
        )
        async with httpx.AsyncClient() as http:
            res = await _runner_factory(http).run(target)

    assert res.output is not None
    assert sorted(res.succeeded_tools) == ["cloudflare_doh", "google_doh"]
    assert res.failed_tools == []
    a_key = "A:104.21.48.21"
    data = res.output.data
    assert a_key in data.concordance
    assert sorted(data.concordance[a_key]) == ["cloudflare_doh", "google_doh"]
    # One canonical record after dedupe.
    assert sum(1 for r in data.records if r.type == "A") == 1


@pytest.mark.asyncio
async def test_only_one_resolver_returns_still_succeeds_with_single_attribution() -> None:
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    async with respx.mock(assert_all_called=False) as router:
        _mount_full_resolver(
            router, "https://cloudflare-dns.com/dns-query", _cloudflare_a_response()
        )
        # Google: 500 on every type -> tool returns ToolError -> failed.
        router.get(url__regex=r"https://dns\.google/resolve\?.*").mock(
            return_value=httpx.Response(500, text="boom")
        )
        async with httpx.AsyncClient() as http:
            res = await _runner_factory(http).run(target)

    assert res.output is not None
    assert res.succeeded_tools == ["cloudflare_doh"]
    assert len(res.failed_tools) == 1
    assert res.failed_tools[0][0] == "google_doh"
    data = res.output.data
    assert data.concordance["A:104.21.48.21"] == ["cloudflare_doh"]


@pytest.mark.asyncio
async def test_both_resolvers_fail_yields_no_output() -> None:
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    async with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=r"https://cloudflare-dns\.com/dns-query\?.*").mock(
            return_value=httpx.Response(500, text="cf down")
        )
        router.get(url__regex=r"https://dns\.google/resolve\?.*").mock(
            return_value=httpx.Response(500, text="g down")
        )
        async with httpx.AsyncClient() as http:
            res = await _runner_factory(http).run(target)

    assert res.output is None
    assert res.succeeded_tools == []
    assert {slug for slug, _ in res.failed_tools} == {"cloudflare_doh", "google_doh"}


@pytest.mark.asyncio
async def test_active_scan_attempt_when_target_matches_allowed_host() -> None:
    # Construct a target whose host equals one of the tool's allowed_hosts.
    target = TargetRef(
        type=TargetType.DOMAIN,
        value=next(iter(CloudflareDohTool.allowed_hosts)),
    )
    async with respx.mock(assert_all_called=False) as router:
        # Force the OTHER tool to fail fast so it can't make a real request.
        router.get(url__regex=r"https://dns\.google/resolve\?.*").mock(
            return_value=httpx.Response(500, text="g down")
        )
        async with httpx.AsyncClient() as http:
            runner = _runner_factory(http)
            with pytest.raises(ActiveScanAttemptError):
                await runner.run(target)


@pytest.mark.asyncio
async def test_txt_dmarc_parsing() -> None:
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    dmarc_txt = "v=DMARC1; p=reject; rua=mailto:dmarc@acme.com; pct=100"
    txt_payload = {
        "Status": 0,
        "Question": [{"name": "acme.com.", "type": 16}],
        "Answer": [
            {"name": "acme.com.", "type": 16, "TTL": 300, "data": f'"{dmarc_txt}"'},
        ],
    }
    async with respx.mock(assert_all_called=False) as router:
        # Cloudflare returns TXT only; everything else empty.
        for type_name in ("A", "AAAA", "MX", "NS", "TXT", "CNAME", "SOA", "CAA"):
            payload = txt_payload if type_name == "TXT" else _empty_response(type_name)
            router.get(
                url__regex=rf"https://cloudflare-dns\.com/dns-query\?name={DOMAIN}&type={type_name}$"
            ).mock(return_value=httpx.Response(200, json=payload))
        # Google: full failure so we exercise the single-resolver path.
        router.get(url__regex=r"https://dns\.google/resolve\?.*").mock(
            return_value=httpx.Response(500, text="g down")
        )
        async with httpx.AsyncClient() as http:
            res = await _runner_factory(http).run(target)

    assert res.output is not None
    txts = res.output.data.txt_analysis
    assert any(t.kind == "dmarc" and t.parsed.get("p") == "reject" for t in txts)
