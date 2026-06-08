"""recon.whois engine — integration-level tests with mocked RDAP endpoint."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
import respx

from osint_common.engines import EngineRunner, TargetRef, TargetType
from osint_common.engines.recon.whois.engine import WhoisEngine
from osint_common.engines.registry import discover_engines

DOMAIN = "acme.com"
RDAP_URL_RE = r"https://rdap\.org/domain/.*"


def _rdap_response() -> dict[str, Any]:
    return {
        "objectClassName": "domain",
        "ldhName": "ACME.COM",
        "status": ["client transfer prohibited", "server delete prohibited"],
        "events": [
            {"eventAction": "registration", "eventDate": "1995-08-14T04:00:00Z"},
            {"eventAction": "expiration", "eventDate": "2030-08-13T04:00:00Z"},
            {"eventAction": "last changed", "eventDate": "2023-08-14T07:01:34Z"},
        ],
        "nameservers": [{"ldhName": "NS1.ACME.COM"}, {"ldhName": "NS2.ACME.COM"}],
        "entities": [
            {
                "roles": ["registrar"],
                "vcardArray": [
                    "vcard",
                    [
                        ["version", {}, "text", "4.0"],
                        ["fn", {}, "text", "MarkMonitor Inc."],
                    ],
                ],
            },
            {
                "roles": ["registrant"],
                "vcardArray": ["vcard", [["fn", {}, "text", "Acme Corporation"]]],
            },
        ],
    }


@dataclass
class _Ctx:
    http: httpx.AsyncClient
    redis: Any = None
    settings: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.settings is None:
            self.settings = {}


def _runner(http: httpx.AsyncClient) -> EngineRunner:
    return EngineRunner(WhoisEngine, ctx_factory=lambda: _Ctx(http=http))


@pytest.mark.asyncio
async def test_full_parsing_of_rdap_record() -> None:
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    async with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=RDAP_URL_RE).mock(
            return_value=httpx.Response(200, json=_rdap_response())
        )
        async with httpx.AsyncClient() as http:
            res = await _runner(http).run(target)

    assert res.output is not None
    assert res.succeeded_tools == ["rdap"]

    data = res.output.data
    assert data.available is True
    assert data.privacy_protected is False
    assert data.registrar == "MarkMonitor Inc."
    assert data.registrant == "Acme Corporation"
    assert data.created_at is not None and data.created_at.year == 1995
    assert data.expires_at is not None and data.expires_at.year == 2030
    assert data.updated_at is not None and data.updated_at.year == 2023
    assert data.nameservers == ["ns1.acme.com", "ns2.acme.com"]
    assert "client transfer prohibited" in data.status_codes
    assert data.source == "rdap"


@pytest.mark.asyncio
async def test_domain_not_found_returns_structured_unavailable() -> None:
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    async with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=RDAP_URL_RE).mock(return_value=httpx.Response(404))
        async with httpx.AsyncClient() as http:
            res = await _runner(http).run(target)

    assert res.output is not None
    data = res.output.data
    assert data.available is False
    assert data.registrar is None
    assert data.registrant is None
    assert data.created_at is None
    assert data.expires_at is None
    assert data.updated_at is None
    assert data.nameservers == []
    assert data.notes
    assert any("404" in note or "not found" in note.lower() for note in data.notes)


@pytest.mark.asyncio
async def test_server_unavailable_network_error() -> None:
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    async with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=RDAP_URL_RE).mock(side_effect=httpx.ConnectError("boom"))
        async with httpx.AsyncClient() as http:
            res = await _runner(http).run(target)

    assert res.output is not None
    data = res.output.data
    assert data.available is False
    assert data.notes


@pytest.mark.asyncio
async def test_privacy_redacted_registrant_name() -> None:
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    doc = copy.deepcopy(_rdap_response())
    # Registrant entity present but with a redacted placeholder name.
    doc["entities"][1]["vcardArray"][1][0][3] = "REDACTED FOR PRIVACY"
    async with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=RDAP_URL_RE).mock(return_value=httpx.Response(200, json=doc))
        async with httpx.AsyncClient() as http:
            res = await _runner(http).run(target)

    assert res.output is not None
    data = res.output.data
    assert data.available is True
    assert data.privacy_protected is True
    assert data.registrant is None
    # Privacy only concerns the registrant — registrar/nameservers remain.
    assert data.registrar == "MarkMonitor Inc."
    assert data.nameservers == ["ns1.acme.com", "ns2.acme.com"]


@pytest.mark.asyncio
async def test_public_registrant_name_containing_privacy_word_is_kept() -> None:
    # Regression: a legitimate, publicly-disclosed registrant whose name merely
    # contains a word like "Privacy" must NOT be flagged as redacted.
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    doc = copy.deepcopy(_rdap_response())
    doc["entities"][1]["vcardArray"][1][0][3] = "Privacy International"
    async with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=RDAP_URL_RE).mock(return_value=httpx.Response(200, json=doc))
        async with httpx.AsyncClient() as http:
            res = await _runner(http).run(target)

    assert res.output is not None
    data = res.output.data
    assert data.available is True
    assert data.privacy_protected is False
    assert data.registrant == "Privacy International"


@pytest.mark.asyncio
async def test_redacted_array_for_contact_field_keeps_public_name() -> None:
    # Regression: an RFC 9537 `redacted` array that only hides contact fields
    # (e.g. the registrant email) must leave the public registrant name intact.
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    doc = copy.deepcopy(_rdap_response())
    doc["redacted"] = [
        {
            "name": {"type": "Registrant Email"},
            "prePath": "$.entities[?(@.roles[0]=='registrant')].vcardArray[1][?(@[0]=='email')]",
            "method": "removal",
        }
    ]
    async with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=RDAP_URL_RE).mock(return_value=httpx.Response(200, json=doc))
        async with httpx.AsyncClient() as http:
            res = await _runner(http).run(target)

    assert res.output is not None
    data = res.output.data
    assert data.available is True
    assert data.privacy_protected is False
    assert data.registrant == "Acme Corporation"


@pytest.mark.asyncio
async def test_redacted_array_targeting_registrant_name_is_redacted() -> None:
    # The `redacted` array explicitly targets the registrant NAME -> redacted,
    # even though the vCard still carries a (placeholder-free) value.
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    doc = copy.deepcopy(_rdap_response())
    doc["redacted"] = [
        {
            "name": {"type": "Registrant Name"},
            "prePath": "$.entities[?(@.roles[0]=='registrant')].vcardArray[1][?(@[0]=='fn')]",
            "method": "removal",
        }
    ]
    async with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=RDAP_URL_RE).mock(return_value=httpx.Response(200, json=doc))
        async with httpx.AsyncClient() as http:
            res = await _runner(http).run(target)

    assert res.output is not None
    data = res.output.data
    assert data.available is True
    assert data.privacy_protected is True
    assert data.registrant is None


@pytest.mark.asyncio
async def test_privacy_when_registrant_entity_absent() -> None:
    target = TargetRef(type=TargetType.DOMAIN, value=DOMAIN)
    doc = copy.deepcopy(_rdap_response())
    # Drop the registrant entity entirely (post-GDPR redaction).
    doc["entities"] = [doc["entities"][0]]
    async with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=RDAP_URL_RE).mock(return_value=httpx.Response(200, json=doc))
        async with httpx.AsyncClient() as http:
            res = await _runner(http).run(target)

    assert res.output is not None
    data = res.output.data
    assert data.available is True
    assert data.privacy_protected is True
    assert data.registrant is None
    assert data.registrar == "MarkMonitor Inc."


def test_engine_is_auto_discovered() -> None:
    engines = discover_engines()
    assert "whois" in engines
    assert engines["whois"] is WhoisEngine
