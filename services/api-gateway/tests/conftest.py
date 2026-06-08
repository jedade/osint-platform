"""Pytest fixtures for api-gateway tests."""

from __future__ import annotations

import os

os.environ.setdefault("REDIS_PASSWORD", "test")
os.environ.setdefault(
    "INTER_SERVICE_HMAC_SECRET",
    "CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC",
)
