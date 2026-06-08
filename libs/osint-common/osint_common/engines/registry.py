"""Auto-discovery of engines via package walk.

Engines opt in simply by exposing a class that satisfies the `Engine`
Protocol from a submodule of `osint_common.engines.<family>.<slug>.engine`.

Discovery is import-driven (we walk the package tree with `pkgutil`), so
engines never need to register themselves explicitly.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from collections import defaultdict

from pydantic import BaseModel

from .base import Engine


def _looks_like_engine(obj: object) -> bool:
    """Heuristic: a class with the engine ClassVars set (not the Protocol itself)."""
    if not inspect.isclass(obj):
        return False
    if obj is Engine:
        return False
    required = (
        "family",
        "slug",
        "name",
        "version",
        "target_types",
        "output_schema",
        "tools",
        "requires_at_least",
        "timeout_seconds",
    )
    if not all(hasattr(obj, attr) for attr in required):
        return False
    schema = getattr(obj, "output_schema", None)
    if not (inspect.isclass(schema) and issubclass(schema, BaseModel)):
        return False
    if not callable(getattr(obj, "normalize", None)):
        return False
    return True


def discover_engines(package: str = "osint_common.engines") -> dict[str, type[Engine]]:
    """Walk `package` recursively and return {engine.slug: cls}.

    Safe to call multiple times (Python module cache deduplicates imports).
    Modules that fail to import are skipped — discovery must never crash the
    caller because of a broken third-party engine.
    """
    root = importlib.import_module(package)
    found: dict[str, type[Engine]] = {}

    if not hasattr(root, "__path__"):
        return found

    for mod_info in pkgutil.walk_packages(root.__path__, prefix=f"{package}."):
        try:
            module = importlib.import_module(mod_info.name)
        except Exception:  # noqa: BLE001 — discovery is best-effort
            continue
        for _, member in inspect.getmembers(module, inspect.isclass):
            if member.__module__ != module.__name__:
                continue  # ignore re-exports
            if _looks_like_engine(member):
                found[member.slug] = member  # type: ignore[assignment]

    return found


def discover_families(
    package: str = "osint_common.engines",
) -> dict[str, list[type[Engine]]]:
    """Group discovered engines by their `family` attribute."""
    by_family: dict[str, list[type[Engine]]] = defaultdict(list)
    for cls in discover_engines(package).values():
        by_family[cls.family].append(cls)
    return dict(by_family)
