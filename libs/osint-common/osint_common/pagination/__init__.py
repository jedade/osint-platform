"""Uniform pagination — bounded `limit` and `offset` to prevent resource abuse.

API4 (Unrestricted Resource Consumption): every list endpoint MUST accept these
parameters with a hard server-side cap on `limit`.
"""

from osint_common.pagination.page import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    Page,
    PageParams,
)

__all__ = ["DEFAULT_LIMIT", "MAX_LIMIT", "Page", "PageParams"]
