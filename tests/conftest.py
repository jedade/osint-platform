"""Root pytest conftest — shared markers + path setup.

Each suite (security, compliance, e2e) has its own conftest with the heavier
fixtures it needs (testcontainers, FastAPI clients).
"""

from __future__ import annotations

import sys
from pathlib import Path

# Make `libs/osint-common` and services importable when pytest is run from repo root.
_ROOT = Path(__file__).resolve().parent.parent
for path in (
    _ROOT / "libs" / "osint-common",
    _ROOT / "services" / "auth-service",
    _ROOT / "services" / "iam-service",
    _ROOT / "services" / "api-gateway",
):
    if path.exists() and str(path) not in sys.path:
        sys.path.insert(0, str(path))
