"""Offline / test stub provider.

Returns `schema.model_construct()` — a Pydantic instance built without
validation, so the schema's defaults (and any explicit overrides passed at
construction time) drive the response. Useful for:

- Unit tests that exercise the router without any network.
- Dev runs where no API key is set.

This provider NEVER raises, so place it LAST in a router chain unless you
specifically want to short-circuit real providers.
"""

from __future__ import annotations

from typing import Any, ClassVar, Literal, TypeVar

from pydantic import BaseModel

from ..base import StructuredResponse

T = TypeVar("T", bound=BaseModel)


class StubLLMClient:
    name: ClassVar[str] = "stub"
    cost_tier: ClassVar[Literal["free", "paid", "local"]] = "local"
    default_model: ClassVar[str] = "stub-echo"

    def __init__(self, *, overrides: dict[str, Any] | None = None) -> None:
        # Optional per-instance overrides applied on top of model defaults.
        self._overrides = overrides or {}

    async def chat_structured(
        self,
        system: str,
        user: str,
        schema: type[T],
        prompt_version: str,
        *,
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> StructuredResponse[T]:
        parsed = schema.model_construct(**self._overrides)
        return StructuredResponse(
            parsed=parsed,
            provider=self.name,
            model=model or self.default_model,
            prompt_version=prompt_version,
            latency_ms=0,
            cost_usd=0.0,
            raw_text="",
        )
