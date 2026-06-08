"""Free-tier LLM provider abstraction + router.

Public surface:

- `LLMClient` Protocol every provider implements.
- `LLMRouter` — tries providers in chain order, falling through on rate-limit
  or schema-invalid output.
- `StructuredResponse[T]` — uniform return type with provenance for audit.
- Exceptions: `LLMError`, `LLMRateLimitError`, `LLMInvalidOutputError`.

No paid Claude API is used here — providers wrap free tiers of Groq, Gemini,
Cerebras, Mistral, plus a `StubLLMClient` for tests / dev without API keys.
The Protocol is shaped so a local Ollama (or RAG-augmented) provider can be
added later without touching consumers.
"""

from __future__ import annotations

from .base import (
    LLMClient,
    LLMError,
    LLMInvalidOutputError,
    LLMRateLimitError,
    StructuredResponse,
)
from .prompts import PromptTemplate
from .router import LLMRouter

__all__ = [
    "LLMClient",
    "LLMError",
    "LLMInvalidOutputError",
    "LLMRateLimitError",
    "LLMRouter",
    "PromptTemplate",
    "StructuredResponse",
]
