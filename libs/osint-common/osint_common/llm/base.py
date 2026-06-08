"""LLM provider Protocol + uniform response/exception types.

`StructuredResponse` is the single return type for every provider, regardless
of vendor SDK. Consumers downstream get the parsed Pydantic instance plus
enough provenance (provider, model, prompt_version, raw_text) to make every
LLM-narrated finding auditable and replayable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Generic, Literal, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """Base class for all LLM-related failures."""


class LLMRateLimitError(LLMError):
    """Provider signalled rate-limit (HTTP 429 or quota exhausted)."""


class LLMInvalidOutputError(LLMError):
    """Provider returned text that did not validate against the schema."""


@dataclass(slots=True)
class StructuredResponse(Generic[T]):
    """Schema-validated LLM response with full provenance."""

    parsed: T
    provider: str
    model: str
    prompt_version: str
    latency_ms: int
    cost_usd: float = 0.0
    raw_text: str = ""


@runtime_checkable
class LLMClient(Protocol):
    """One provider. `cost_tier='local'` is reserved for a future Ollama client."""

    name: ClassVar[str]
    cost_tier: ClassVar[Literal["free", "paid", "local"]]
    default_model: ClassVar[str]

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
    ) -> StructuredResponse[T]: ...
