"""Fallback chain across `LLMClient` providers.

Behaviour:

- Iterate providers in order.
- A provider that raises `LLMRateLimitError` or `LLMInvalidOutputError`
  triggers fall-through to the next provider.
- Any other exception is wrapped in `LLMError` and also triggers fall-through
  (so a transient HTTP fault on one free tier does not break the run).
- If every provider failed, re-raise the LAST exception captured.

Each successful call is logged with the provider name + latency.
"""

from __future__ import annotations

from typing import TypeVar

import structlog
from pydantic import BaseModel

from .base import (
    LLMClient,
    LLMError,
    LLMInvalidOutputError,
    LLMRateLimitError,
    StructuredResponse,
)

T = TypeVar("T", bound=BaseModel)

_log = structlog.get_logger(__name__)


class LLMRouter:
    """Try each provider in `chain`; first success wins."""

    def __init__(self, chain: list[LLMClient]) -> None:
        if not chain:
            raise ValueError("LLMRouter requires at least one provider")
        self._chain = chain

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
        last_error: Exception | None = None
        for provider in self._chain:
            try:
                resp = await provider.chat_structured(
                    system=system,
                    user=user,
                    schema=schema,
                    prompt_version=prompt_version,
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                _log.info(
                    "llm_response",
                    provider=provider.name,
                    model=resp.model,
                    latency_ms=resp.latency_ms,
                    prompt_version=prompt_version,
                )
                return resp
            except (LLMRateLimitError, LLMInvalidOutputError) as e:
                last_error = e
                _log.warning(
                    "llm_provider_fallthrough",
                    provider=provider.name,
                    reason=type(e).__name__,
                    error=str(e),
                )
                continue
            except Exception as e:  # noqa: BLE001 — bound to the provider boundary
                last_error = LLMError(f"{provider.name}: {type(e).__name__}: {e}")
                _log.warning(
                    "llm_provider_error",
                    provider=provider.name,
                    error=str(e),
                )
                continue

        assert last_error is not None
        if isinstance(last_error, LLMError):
            raise last_error
        raise LLMError(str(last_error)) from last_error
