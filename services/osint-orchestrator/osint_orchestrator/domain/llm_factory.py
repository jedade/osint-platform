"""Build the LLM router from settings.

Each provider reads its own API key from the environment at call time
(see `_openai_compat.py:api_key_env`). We just decide ORDER here based on
`Settings.LLM_PROVIDER_CHAIN`. Providers with no key behave like rate-limit
errors — the router falls through.

The stub provider is always appended as a final safety net so the chain
NEVER raises in dev, even with zero API keys set.
"""

from __future__ import annotations

from osint_common.llm.base import LLMClient
from osint_common.llm.providers.cerebras import CerebrasClient
from osint_common.llm.providers.gemini import GeminiClient
from osint_common.llm.providers.groq import GroqClient
from osint_common.llm.providers.mistral import MistralClient
from osint_common.llm.providers.stub import StubLLMClient
from osint_common.llm.router import LLMRouter

from osint_orchestrator.config import Settings

_PROVIDER_FACTORIES: dict[str, type[LLMClient]] = {
    "groq": GroqClient,
    "gemini": GeminiClient,
    "cerebras": CerebrasClient,
    "mistral": MistralClient,
    "stub": StubLLMClient,
}


def build_llm_router(settings: Settings) -> LLMRouter:
    chain: list[LLMClient] = []
    seen: set[str] = set()
    for name in settings.LLM_PROVIDER_CHAIN:
        if name in seen:
            continue
        seen.add(name)
        factory = _PROVIDER_FACTORIES.get(name)
        if factory is None:
            continue  # unknown name in config — skip
        chain.append(factory())
    # Guarantee a non-empty chain — the stub never errors.
    if not any(isinstance(c, StubLLMClient) for c in chain):
        chain.append(StubLLMClient())
    return LLMRouter(chain=chain)
