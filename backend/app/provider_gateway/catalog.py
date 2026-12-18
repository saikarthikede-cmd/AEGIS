"""Closed provider catalog for the multi-provider release.

Each provider is a fixed host with a fixed base URL, a key-prefix hint for
recognition (never probing), a default model and a payload shape. The base URL
is never taken from the caller.

Supported here: Groq, Google Gemini, OpenRouter, OpenAI (paid). Any other key
format is "not supported yet".
"""

from __future__ import annotations

from dataclasses import dataclass

# Key prefixes that belong to a provider we do NOT support, so we can say so
# clearly instead of "unknown".
UNSUPPORTED_KEY_PREFIXES: tuple[tuple[str, str], ...] = (
    ("sk-ant-", "Anthropic"),
    ("xai-", "xAI"),
)


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    title: str
    base_url: str
    key_prefixes: tuple[str, ...]
    default_model: str
    # Providers differ on the completion-token limit field name.
    max_tokens_field: str
    supports_reasoning_effort: bool
    data_warning: str


PROVIDERS: dict[str, ProviderSpec] = {
    "groq": ProviderSpec(
        name="groq",
        title="Groq",
        base_url="https://api.groq.com/openai/v1",
        key_prefixes=("gsk_",),
        default_model="openai/gpt-oss-20b",
        max_tokens_field="max_completion_tokens",
        supports_reasoning_effort=True,
        data_warning=(
            "Groq: check the current terms and data controls before sending."
        ),
    ),
    "gemini": ProviderSpec(
        name="gemini",
        title="Google Gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        key_prefixes=("AIza", "AQ."),
        default_model="gemini-2.0-flash",
        max_tokens_field="max_tokens",
        supports_reasoning_effort=False,
        data_warning=(
            "Google Gemini free tier: Google may use and review what is sent. "
            "Made-up data only."
        ),
    ),
    "openrouter": ProviderSpec(
        name="openrouter",
        title="OpenRouter",
        base_url="https://openrouter.ai/api/v1",
        key_prefixes=("sk-or-",),
        default_model="openai/gpt-4o-mini",
        max_tokens_field="max_tokens",
        supports_reasoning_effort=False,
        data_warning=(
            "OpenRouter: retention depends on the account's privacy settings."
        ),
    ),
    "openai": ProviderSpec(
        name="openai",
        title="OpenAI",
        base_url="https://api.openai.com/v1",
        key_prefixes=("sk-proj-", "sk-"),
        default_model="gpt-4o-mini",
        max_tokens_field="max_tokens",
        supports_reasoning_effort=False,
        data_warning=(
            "OpenAI: paid account; data handling follows your OpenAI agreement."
        ),
    ),
}

PROVIDER_NAMES: tuple[str, ...] = tuple(PROVIDERS)
DEFAULT_PROVIDER = "groq"


def get_spec(name: str) -> ProviderSpec | None:
    return PROVIDERS.get(name)


def credential_name(provider: str) -> str:
    """Windows Credential Manager target for one provider's API key."""
    return f"aegis:provider:{provider}:api-key"


def recognise_key(api_key: str) -> tuple[str | None, str | None]:
    """Return ``(provider_name, unsupported_label)`` for a pasted key.

    Exactly one of the two is set (or both are ``None`` for unknown). The prefix
    is only a hint; the user confirms the provider.
    """
    key = (api_key or "").strip()
    if not key:
        return None, None
    for prefix, label in UNSUPPORTED_KEY_PREFIXES:
        if key.startswith(prefix):
            return None, label
    # Check the OpenRouter prefix before the generic "sk-" prefix.
    for prefix in ("sk-or-",):
        if key.startswith(prefix):
            return "openrouter", None
    for name, spec in PROVIDERS.items():
        if any(key.startswith(prefix) for prefix in spec.key_prefixes):
            return name, None
    return None, None
