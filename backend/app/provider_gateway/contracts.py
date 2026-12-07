"""Gateway contracts: adapter protocol, request/response types, errors."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ProviderRequest:
    """A fully-assembled, sanitized request ready to be judged and sent."""

    provider: str
    model: str
    agent: str
    task: str
    system_prompt: str
    user_content: str
    max_tokens: int = 1024
    temperature: float = 0.0
    # Optional reasoning-effort hint for reasoning models (e.g. Groq gpt-oss).
    # ``None`` lets the provider apply its default. A bounded value prevents a
    # runaway hidden-reasoning loop from consuming the whole completion budget and
    # returning empty content.
    reasoning_effort: str | None = None


@dataclass(frozen=True)
class ProviderResponse:
    text: str
    model: str
    provider: str
    usage: dict[str, int] = field(default_factory=dict)


class ProviderAdapter(Protocol):
    """Sends one request to one provider. Implementations perform the HTTP call."""

    name: str

    def serialize_payload(self, request: ProviderRequest) -> bytes: ...

    def complete(
        self,
        request: ProviderRequest,
        *,
        api_key: str,
        payload_bytes: bytes,
    ) -> ProviderResponse: ...


class GatewayError(Exception):
    """Generic gateway failure (never includes payload content)."""

    code = "gateway_error"


class ProviderUnavailableError(GatewayError):
    code = "provider_unavailable"


class EgressBlockedError(GatewayError):
    """A control refused the disclosure; nothing was transmitted."""

    code = "egress_blocked"


class ApprovalError(GatewayError):
    code = "approval_invalid"


class ResponseValidationError(GatewayError):
    code = "response_invalid"
