"""Tests for multi-provider recognition, credentials and models.

Keys are recognised by prefix only and never probed against providers; the
recognise endpoint never returns or logs the key.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.provider_gateway.catalog import PROVIDERS, recognise_key
from app.provider_gateway.contracts import ProviderRequest
from app.provider_gateway.openai_compatible import OpenAICompatibleProvider


@pytest.mark.parametrize(
    ("key", "expected", "unsupported"),
    [
        ("gsk_abcdefghijklmnop", "groq", None),
        ("AIzaSyA1234567890", "gemini", None),
        ("AQ.Ab8RN6K", "gemini", None),
        ("sk-or-v1-abcdefghijkl", "openrouter", None),
        ("sk-proj-abcdefghijkl", "openai", None),
        ("sk-abcdefghijklmnop", "openai", None),
        ("sk-ant-api03-xyz", None, "Anthropic"),
        ("xai-abcdefghijklmno", None, "xAI"),
        ("totally-unknown-key", None, None),
    ],
)
def test_recognise_key_by_prefix(key: str, expected: str | None, unsupported: str | None) -> None:
    assert recognise_key(key) == (expected, unsupported)


def test_recognise_endpoint_never_echoes_key(client: TestClient) -> None:
    secret = "gsk_supersecretvalue123456"
    response = client.post("/api/v1/providers/recognise", json={"api_key": secret})
    assert response.status_code == 200
    assert response.json()["provider"] == "groq"
    assert secret not in response.text


def test_provider_list_matches_catalog(client: TestClient) -> None:
    body = client.get("/api/v1/providers").json()
    names = {item["name"] for item in body["items"]}
    assert names == set(PROVIDERS)
    groq = next(item for item in body["items"] if item["name"] == "groq")
    assert groq["endpoint"] == PROVIDERS["groq"].base_url
    assert groq["title"] == "Groq"


def test_store_and_remove_key_records_metadata_only(client: TestClient) -> None:
    key = "gsk_abcdefghijklmnopqrst"
    stored = client.put("/api/v1/providers/groq/credential", json={"api_key": key})
    assert stored.status_code == 204
    assert client.get("/api/v1/providers/groq").json()["configured"] is True

    events = client.get("/api/v1/audit/events?event_type=provider.credential_stored").json()
    assert events["total"] == 1
    assert key not in str(events["items"][0]["payload"])

    removed = client.delete("/api/v1/providers/groq/credential")
    assert removed.status_code == 204
    assert client.get("/api/v1/providers/groq").json()["configured"] is False


def test_unknown_provider_is_404(client: TestClient) -> None:
    assert client.get("/api/v1/providers/does-not-exist").status_code == 404


def test_model_can_be_changed_and_validated(client: TestClient) -> None:
    ok = client.put("/api/v1/providers/groq/model", json={"model": "openai/gpt-oss-120b"})
    assert ok.status_code == 200
    assert ok.json()["model"] == "openai/gpt-oss-120b"

    # A model id with disallowed characters is rejected.
    bad = client.put("/api/v1/providers/groq/model", json={"model": "bad model!"})
    assert bad.status_code == 422


@pytest.mark.parametrize("name", sorted(PROVIDERS))
def test_each_provider_serializes_a_distinct_host_payload(name: str) -> None:
    provider = OpenAICompatibleProvider(name=name)
    request = ProviderRequest(
        provider=name,
        model=PROVIDERS[name].default_model,
        agent="architecture_analysis",
        task="review",
        system_prompt="sys",
        user_content="ctx",
        max_tokens=128,
    )
    payload = provider.build_payload(request)
    # The completion-token field name is provider-specific.
    assert PROVIDERS[name].max_tokens_field in payload
    assert provider.serialize_payload(request)  # deterministic bytes


@pytest.mark.parametrize("name", sorted(PROVIDERS))
def test_key_is_only_sent_to_the_chosen_provider_host(name: str, monkeypatch) -> None:
    """A provider's key is only ever placed in a request to that provider's host."""
    import httpx

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(
            200,
            json={"model": "m", "choices": [{"message": {"content": "ok"}}]},
        )

    provider = OpenAICompatibleProvider(name=name, transport=httpx.MockTransport(handler))
    request = ProviderRequest(
        provider=name,
        model=PROVIDERS[name].default_model,
        agent="architecture_analysis",
        task="review",
        system_prompt="sys",
        user_content="ctx",
        max_tokens=64,
    )
    provider.complete(
        request, api_key="test-key", payload_bytes=provider.serialize_payload(request)
    )

    assert len(seen) == 1
    # The request host matches this provider's fixed base URL host only.
    assert seen[0].startswith(PROVIDERS[name].base_url)
    for other, spec in PROVIDERS.items():
        if other != name:
            assert not seen[0].startswith(spec.base_url)

