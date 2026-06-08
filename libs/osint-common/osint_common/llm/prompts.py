"""Versioned prompt template carrier.

Prompt versions ship with every `StructuredResponse` so we can replay an
older narration when the template changes — important for audit and for
regression-testing the model after a router-chain rewrite.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PromptTemplate:
    """A pinned (system, user) pair plus a semver-ish version label.

    `user` may contain `str.format`-style placeholders; callers render with
    `template.render(**kwargs)` to obtain the final user message.
    """

    system: str
    user: str
    version: str

    def render(self, **kwargs: object) -> tuple[str, str]:
        return self.system, self.user.format(**kwargs)
