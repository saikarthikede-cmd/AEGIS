"""OpenAI-compatible provider adapter.

A single, explicit HTTPS client. The base URL is fixed per provider from the
closed catalog; the adapter never reads arbitrary URLs from the caller. Provider
quirks (completion-token field name, reasoning effort) are normalised into
:class:`ProviderResponse`.
"""

from __future__ import annotations

import json

import httpx

from app.provider_gateway.catalog import PROVIDERS, get_spec
from app.provider_gateway.contracts import (
    ProviderRequest,
    ProviderResponse,
    ProviderUnavailableError,
)

DEFAULT_TIMEOUT_SECONDS = 60.0
# Backwards-compatible alias: provider name -> fixed base URL.
ALLOWED_PROVIDER_BASE_URLS = {name: spec.base_url for name, spec in PROVIDERS.items()}


class OpenAICompatibleProvider:
    """Sends chat-completions requests only to explicit provider allowlist hosts."""

    def __init__(
        self,
        *,
        name: str,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        spec = get_spec(name)
        if spec is None:
            raise ValueError("provider_not_allowlisted")
        self.name = name
        self._spec = spec
        self._base_url = spec.base_url.rstrip("/")
        self._timeout = timeout
        self._transport = transport

    def build_payload(self, request: ProviderRequest) -> dict:
        if request.provider != self.name:
            raise ProviderUnavailableError("provider_adapter_mismatch")
        payload = {
            "model": request.model,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_content},
            ],
            self._spec.max_tokens_field: request.max_tokens,
            "temperature": request.temperature,
        }
        if request.reasoning_effort and self._spec.supports_reasoning_effort:
            payload["reasoning_effort"] = request.reasoning_effort
        return payload

    def serialize_payload(self, request: ProviderRequest) -> bytes:
        if request.provider != self.name:
            raise ProviderUnavailableError("provider_adapter_mismatch")
        return json.dumps(
            self.build_payload(request),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")

    def complete(
        self,
        request: ProviderRequest,
        *,
        api_key: str,
        payload_bytes: bytes,
    ) -> ProviderResponse:
        if self.serialize_payload(request) != payload_bytes:
            raise ProviderUnavailableError("provider_payload_serialization_mismatch")
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        url = f"{self._base_url}/chat/completions"
        try:
            with httpx.Client(
                timeout=self._timeout,
                transport=self._transport,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                response = client.post(url, headers=headers, content=payload_bytes)
        except httpx.HTTPError as exc:
            # Never leak URLs, headers or payloads; providers can echo them.
            raise ProviderUnavailableError("provider_request_failed") from exc

        if response.status_code >= 400:
            raise ProviderUnavailableError(f"provider_status_{response.status_code}")

        try:
            data = response.json()
            text = _extract_text(data)
            model = str(data.get("model", request.model))
            usage = _extract_usage(data)
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise ProviderUnavailableError("provider_response_malformed") from exc

        return ProviderResponse(text=text, model=model, provider=self.name, usage=usage)


def _extract_text(data: dict) -> str:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("no choices")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise ValueError("no message")
    content = message.get("content")
    if not isinstance(content, str):
        raise ValueError("no content")
    return content


def _extract_usage(data: dict) -> dict[str, int]:
    usage = data.get("usage")
    if not isinstance(usage, dict):
        return {}
    result: dict[str, int] = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = usage.get(key)
        if isinstance(value, int):
            result[key] = value
    return result
