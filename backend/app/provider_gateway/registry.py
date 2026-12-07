"""Closed provider registry. New hosts require a code/config review."""

from app.provider_gateway.openai_compatible import OpenAICompatibleProvider

GROQ_PROVIDER = "groq"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

_PROVIDERS = {
    GROQ_PROVIDER: OpenAICompatibleProvider(name=GROQ_PROVIDER),
}


def get_provider(name: str) -> OpenAICompatibleProvider:
    try:
        return _PROVIDERS[name]
    except KeyError as exc:
        raise ValueError("provider_not_allowlisted") from exc
