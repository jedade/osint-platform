"""DoH-based DNS tools used by recon.dns."""

from .cloudflare_doh import CloudflareDohTool
from .google_doh import GoogleDohTool

__all__ = ["CloudflareDohTool", "GoogleDohTool"]
