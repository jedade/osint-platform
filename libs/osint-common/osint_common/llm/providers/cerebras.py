"""Cerebras free-tier chat completions (OpenAI-compatible)."""

from __future__ import annotations

from typing import ClassVar, Literal, TypeVar

from pydantic import BaseModel

from ..base import StructuredResponse
from ._openai_compat import openai_compat_chat

T = TypeVar("T", bound=BaseModel)


class CerebrasClient:
    name: ClassVar[str] = "cerebras"
    cost_tier: ClassVar[Literal["free", "paid", "local"]] = "free"
    # Cerebras renamed the 70B family in 2025: `llama3.1-70b` → `llama-3.3-70b`.
    # The older slug now 404s ("model_not_found").
    default_model: ClassVar[str] = "llama-3.3-70b"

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
        return await openai_compat_chat(
            provider_name=self.name,
            base_url="https://api.cerebras.ai/v1/chat/completions",
            api_key_env="CEREBRAS_API_KEY",
            default_model=self.default_model,
            system=system,
            user=user,
            schema=schema,
            prompt_version=prompt_version,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )
