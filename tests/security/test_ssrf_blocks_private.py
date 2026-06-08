"""Security: SafeHTTPClient + validate_url_no_ssrf must block private/reserved IPs.

This is critical for any future OSINT scanner — without SSRF protection a
user-supplied target URL could trick us into hitting internal services or
cloud-metadata endpoints (AWS/GCP/Azure on 169.254.169.254).
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for p in (_ROOT / "libs" / "osint-common",):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest

from osint_common.ssrf import SSRFValidationError, validate_url_no_ssrf

pytestmark = pytest.mark.security


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1/",
        "https://[::1]/",
        "https://10.0.0.1/",
        "https://192.168.1.1/",
        "https://172.16.0.1/",
        "https://169.254.169.254/latest/meta-data/",  # AWS / GCP / Azure metadata
        "https://169.254.1.1/",
        "https://100.64.0.1/",                        # CGNAT
        "https://[fc00::1]/",                         # IPv6 ULA
        "https://[fe80::1]/",                         # IPv6 link-local
    ],
)
def test_private_or_reserved_ip_rejected(url: str) -> None:
    with pytest.raises(SSRFValidationError):
        validate_url_no_ssrf(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/",        # plain HTTP not allowed
        "ftp://example.com/",
        "file:///etc/passwd",
        "gopher://example.com/",
        "data:text/plain,boom",
        "javascript:alert(1)",        # NOT a valid URL form but the validator should not blow up
    ],
)
def test_bad_scheme_rejected(url: str) -> None:
    with pytest.raises(SSRFValidationError):
        validate_url_no_ssrf(url)


def test_userinfo_rejected() -> None:
    with pytest.raises(SSRFValidationError):
        validate_url_no_ssrf("https://user:pass@example.com/")


@pytest.mark.parametrize("port", [22, 25, 3306, 5432, 6379, 9200, 11211, 27017])
def test_dangerous_internal_ports_rejected(port: int) -> None:
    with pytest.raises(SSRFValidationError):
        validate_url_no_ssrf(f"https://example.com:{port}/")
