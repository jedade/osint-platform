"""Tools for the recon.subdomains engine.

Four independent passive sources, each from a different operator, so the
concordance map yields high-confidence findings (a subdomain confirmed by
≥ 2 of these is essentially impossible to fake):

  - CrtShTool         — CT logs (Sectigo)
  - CertSpotterTool   — CT logs (SSLMate) — second CT operator
  - WaybackTool       — historical URL archive (Internet Archive)
  - AlienVaultOTXTool — passive DNS (AT&T Alien Labs)
"""

from .alienvault_otx import AlienVaultOTXTool
from .certspotter import CertSpotterTool
from .crtsh import CrtShTool
from .wayback import WaybackTool

__all__ = ["AlienVaultOTXTool", "CertSpotterTool", "CrtShTool", "WaybackTool"]
