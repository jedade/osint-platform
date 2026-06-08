"""recon.dns engine — passive DNS records via DoH (Cloudflare + Google)."""

from .engine import DnsEngine
from .schema import DnsOutput, DnsRecord, TxtParsed

__all__ = ["DnsEngine", "DnsOutput", "DnsRecord", "TxtParsed"]
