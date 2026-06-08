"""Groq free-tier chat completions (OpenAI-compatible)."""

from __future__ import annotations

from typing import ClassVar, Literal, TypeVar

from pydantic import BaseModel

from ..base import StructuredResponse
from ._openai_compat import openai_compat_chat

T = TypeVar("T", bound=BaseModel)


class GroqClient:
    name: ClassVar[str] = "groq"
    cost_tier: ClassVar[Literal["free", "paid", "local"]] = "free"
    default_model: ClassVar[str] = "llama-3.3-70b-versatile"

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
            base_url="https://api.groq.com/openai/v1/chat/completions",
            api_key_env="GROQ_API_KEY",
            default_model=self.default_model,
            system=system,
            user=user,
            schema=schema,
            prompt_version=prompt_version,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )
