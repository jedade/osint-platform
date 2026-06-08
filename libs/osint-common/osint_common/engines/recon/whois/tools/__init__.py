"""Tools for the recon.whois engine.

A single passive source: RDAP (the JSON successor to port-43 WHOIS), queried
through the registry-agnostic redirector rdap.org. Registration data is
authoritative from the registry, so unlike recon.dns/subdomains there is no
cross-source concordance to compute here.
"""

from .rdap import RdapTool

__all__ = ["RdapTool"]
