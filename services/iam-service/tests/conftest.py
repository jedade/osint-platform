"""Shared pytest fixtures."""

from __future__ import annotations

import os

# Set test env BEFORE importing Settings
os.environ.setdefault("IAM_DB_PASSWORD", "test")
os.environ.setdefault("REDIS_PASSWORD", "test")
os.environ.setdefault(
    "INTER_SERVICE_HMAC_SECRET",
    "CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC",
)
