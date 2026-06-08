"""URL validator that blocks SSRF.

The validator does, in order:
1. Parse URL with `urllib.parse`.
2. Reject any scheme except `https`.
3. Reject userinfo (no `user:pass@host`).
4. Reject obviously bad hosts (empty, IPv6 literal bracket abuse).
5. Resolve the host to ALL its A/AAAA records.
6. Reject if ANY resolved IP falls in a private/reserved range.
7. (Optional) Reject if the host is not in the allowlist.

The resolved IP is returned so callers can pin the connection to that IP and
avoid DNS-rebind attacks at request time (see SafeHTTPClient).
"""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit

# Networks we MUST NOT touch from server-side outbound requests.
PRIVATE_NETWORKS: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = (
    ipaddress.ip_network("0.0.0.0/8"),            # current network
    ipaddress.ip_network("10.0.0.0/8"),           # RFC1918 private
    ipaddress.ip_network("100.64.0.0/10"),        # CGNAT
    ipaddress.ip_network("127.0.0.0/8"),          # loopback
    ipaddress.ip_network("169.254.0.0/16"),       # link-local + cloud metadata
    ipaddress.ip_network("172.16.0.0/12"),        # RFC1918 private
    ipaddress.ip_network("192.0.0.0/24"),         # IETF protocol assignments
    ipaddress.ip_network("192.0.2.0/24"),         # TEST-NET
    ipaddress.ip_network("192.168.0.0/16"),       # RFC1918 private
    ipaddress.ip_network("198.18.0.0/15"),        # network benchmarking
    ipaddress.ip_network("198.51.100.0/24"),      # TEST-NET-2
    ipaddress.ip_network("203.0.113.0/24"),       # TEST-NET-3
    ipaddress.ip_network("224.0.0.0/4"),          # multicast
    ipaddress.ip_network("240.0.0.0/4"),          # reserved future use
    ipaddress.ip_network("255.255.255.255/32"),   # broadcast
    ipaddress.ip_network("::1/128"),              # IPv6 loopback
    ipaddress.ip_network("::/128"),               # unspecified
    ipaddress.ip_network("fc00::/7"),             # IPv6 unique local
    ipaddress.ip_network("fe80::/10"),            # IPv6 link-local
    ipaddress.ip_network("ff00::/8"),             # IPv6 multicast
    ipaddress.ip_network("2001:db8::/32"),        # documentation prefix
    ipaddress.ip_network("64:ff9b::/96"),         # IPv4/IPv6 translation
)

_ALLOWED_SCHEMES = frozenset({"https"})  # NOTE: HTTP intentionally NOT allowed.


class SSRFValidationError(Exception):
    """Raised when a URL fails SSRF validation."""


@dataclass(frozen=True, slots=True)
class ValidatedURL:
    """Result of a successful validation."""

    url: str
    host: str
    port: int
    resolved_ips: tuple[ipaddress.IPv4Address | ipaddress.IPv6Address, ...]


def _is_private(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
        return True
    return any(ip in net for net in PRIVATE_NETWORKS)


def _resolve(host: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Resolve A + AAAA records. Raises socket.gaierror on failure."""
    addresses = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [ipaddress.ip_address(addr[4][0]) for addr in addresses]


def validate_url_no_ssrf(
    url: str,
    *,
    allowed_domains: frozenset[str] | None = None,
    allow_http: bool = False,  # only for tests; never True in production
) -> ValidatedURL:
    """Validate a URL against SSRF risks.

    Args:
        url: URL to validate.
        allowed_domains: optional allowlist of exact-match hostnames.
        allow_http: ONLY for tests against localhost mocks; defaults False.

    Returns:
        `ValidatedURL` with the resolved IPs (use them for connection pinning).

    Raises:
        SSRFValidationError: any of the checks fails.
    """
    if not url or len(url) > 2048:
        raise SSRFValidationError("invalid url length")

    try:
        parts = urlsplit(url)
    except ValueError as e:
        raise SSRFValidationError("invalid url") from e

    schemes = _ALLOWED_SCHEMES | ({"http"} if allow_http else set())
    if parts.scheme not in schemes:
        raise SSRFValidationError(f"scheme not allowed: {parts.scheme}")

    if parts.username or parts.password:
        raise SSRFValidationError("userinfo not allowed in URL")

    host = parts.hostname
    if not host:
        raise SSRFValidationError("missing host")

    # Reject literal IPs that resolve to private space without DNS lookup
    try:
        literal_ip = ipaddress.ip_address(host)
        if _is_private(literal_ip):
            raise SSRFValidationError(f"private IP not allowed: {literal_ip}")
        resolved = [literal_ip]
    except ValueError:
        # Not an IP literal — do DNS resolution
        if allowed_domains is not None and host.lower() not in allowed_domains:
            raise SSRFValidationError(f"host not in allowlist: {host}")
        try:
            resolved = _resolve(host)
        except socket.gaierror as e:
            raise SSRFValidationError(f"dns resolution failed: {host}") from e
        if not resolved:
            raise SSRFValidationError(f"no DNS records for {host}")
        for ip in resolved:
            if _is_private(ip):
                raise SSRFValidationError(f"host resolves to private IP: {host} -> {ip}")

    port = parts.port or (443 if parts.scheme == "https" else 80)
    # Block unusual ports that are often internal-only (defense in depth)
    if port in {22, 23, 25, 110, 135, 139, 143, 445, 3306, 5432, 6379, 9200, 11211, 27017}:
        raise SSRFValidationError(f"port not allowed: {port}")

    return ValidatedURL(
        url=url,
        host=host,
        port=port,
        resolved_ips=tuple(resolved),
    )
