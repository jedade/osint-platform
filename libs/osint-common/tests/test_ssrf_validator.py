"""Tests for SSRF validator — critical security primitive."""

from __future__ import annotations

import ipaddress

import pytest

from osint_common.ssrf import SSRFValidationError, validate_url_no_ssrf
from osint_common.ssrf import validator as _validator


@pytest.fixture(autouse=True)
def _stub_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Résolution DNS stubbée vers une IP publique : ces tests de sécurité ne
    doivent pas dépendre d'un vrai DNS (ex: sub.example.com n'existe pas)."""
    monkeypatch.setattr(
        _validator, "_resolve", lambda host: [ipaddress.ip_address("93.184.216.34")]
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/",
        "https://example.com/path?q=1",
        "https://sub.example.com:443/x",
    ],
)
def test_accepts_public_https(url: str) -> None:
    result = validate_url_no_ssrf(url)
    assert result.url == url


@pytest.mark.parametrize(
    "url",
    [
        # Loopback
        "https://127.0.0.1/",
        "https://[::1]/",
        # RFC1918 private
        "https://10.0.0.1/",
        "https://192.168.1.1/",
        "https://172.16.0.1/",
        # Cloud metadata (AWS / GCP / Azure)
        "https://169.254.169.254/latest/meta-data/",
        # Link-local
        "https://169.254.1.1/",
    ],
)
def test_rejects_private_ips(url: str) -> None:
    with pytest.raises(SSRFValidationError):
        validate_url_no_ssrf(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/",  # http not allowed
        "ftp://example.com/",  # wrong scheme
        "file:///etc/passwd",  # file scheme
        "gopher://example.com/",  # legacy scheme
        "data:text/plain,hello",  # data URL
    ],
)
def test_rejects_bad_schemes(url: str) -> None:
    with pytest.raises(SSRFValidationError):
        validate_url_no_ssrf(url)


def test_rejects_userinfo_in_url() -> None:
    with pytest.raises(SSRFValidationError):
        validate_url_no_ssrf("https://user:pass@example.com/")


def test_rejects_internal_ports() -> None:
    # Port 6379 = Redis, 5432 = Postgres, etc.
    with pytest.raises(SSRFValidationError):
        validate_url_no_ssrf("https://example.com:6379/")


def test_respects_domain_allowlist() -> None:
    allowed = frozenset({"example.com"})
    validate_url_no_ssrf("https://example.com/", allowed_domains=allowed)
    with pytest.raises(SSRFValidationError):
        validate_url_no_ssrf("https://other.com/", allowed_domains=allowed)
