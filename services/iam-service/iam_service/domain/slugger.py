"""Slug generation for organizations.

Uses python-slugify with a length cap. Falls back to appending a short random
suffix if the slug is already taken.
"""

from __future__ import annotations

import secrets

from slugify import slugify

MAX_SLUG_LEN = 80


def make_slug(value: str) -> str:
    base = slugify(value, max_length=MAX_SLUG_LEN, lowercase=True, separator="-")
    return base or f"org-{secrets.token_hex(4)}"


def with_suffix(slug: str) -> str:
    suffix = secrets.token_hex(3)
    return f"{slug[: MAX_SLUG_LEN - len(suffix) - 1]}-{suffix}"
