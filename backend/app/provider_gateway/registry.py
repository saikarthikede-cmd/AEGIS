"""Closed provider registry. New hosts require a code/config review."""

from __future__ import annotations

from app.provider_gateway.catalog import PROVIDERS
from app.provider_gateway.openai_compatible import OpenAICompatibleProvider

# One adapter instance per allowlisted provider, keyed by name.
_PROVIDERS: dict[str, OpenAICompatibleProvider] = {
    name: OpenAICompatibleProvider(name=name) for name in PROVIDERS
}

# Backwards-compatible constants for the default provider.
DEFAULT_PROVIDER = "groq"
GROQ_PROVIDER = "groq"
GROQ_BASE_URL = PROVIDERS["groq"].base_url


def get_provider(name: str) -> OpenAICompatibleProvider:
    try:
        return _PROVIDERS[name]
    except KeyError as exc:
        raise ValueError("provider_not_allowlisted") from exc
