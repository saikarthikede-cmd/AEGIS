"""Gateway tests use mock transport only; no live network access."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from app.policy_engine import engine
from app.policy_engine.contracts import Classification
from app.provider_gateway.approval_models import Approval
from app.provider_gateway.approval_service import create_approval, is_valid
from app.provider_gateway.approval_signatures import (
    approval_challenge,
    verify_approval_signature,
)
from app.provider_gateway.contracts import (
    EgressBlockedError,
    ProviderRequest,
    ProviderResponse,
    ProviderUnavailableError,
)
from app.provider_gateway.credentials import InMemoryCredentialStore
from app.provider_gateway.gateway import DisclosureContext, transmit
from app.provider_gateway.openai_compatible import OpenAICompatibleProvider
from app.workspace.models import Workspace


class CountingAdapter:
    name = "groq"

    def __init__(self) -> None:
        self.calls = 0

    def serialize_payload(self, request: ProviderRequest) -> bytes:
        return OpenAICompatibleProvider(name="groq").serialize_payload(request)

    def complete(self, request, *, api_key: str, payload_bytes: bytes) -> ProviderResponse:
        self.calls += 1
        assert api_key == "test-key"
        assert payload_bytes == self.serialize_payload(request)
        return ProviderResponse("safe answer", request.model, "groq", {"total_tokens": 3})


def _request() -> ProviderRequest:
    return ProviderRequest(
        provider="groq",
        model="openai/gpt-oss-20b",
        agent="security_analysis",
        task="review",
        system_prompt="review only",
        user_content="sanitized source text",
    )


def _context(workspace: Workspace, *, egress: bool) -> DisclosureContext:
    return DisclosureContext(
        workspace_id=workspace.id,
        mode=workspace.mode,
        classification=Classification(workspace.classification),
        provider="groq",
        agent="security_analysis",
        task="review",
        policy_version=engine.POLICY_VERSION,
        sanitized=True,
        residual_secrets=False,
        egress_enabled=egress,
    )


def test_gateway_dormant_blocks_before_credential_or_transport(client, app, workspace) -> None:
    session = app.state.db.session_factory()
    ws = session.get(Workspace, workspace["id"])
    adapter = CountingAdapter()
    credentials = InMemoryCredentialStore()
    credentials.set("groq", "test-key")
    request = _request()
    with pytest.raises(EgressBlockedError, match="external_egress_disabled"):
        transmit(
            session,
            workspace=ws,
            request=request,
            payload_bytes=adapter.serialize_payload(request),
            context=_context(ws, egress=True),
            approval_id="missing",
            adapter=adapter,
            credentials=credentials,
            credential_name="groq",
            settings=app.state.settings,
        )
    assert adapter.calls == 0
    from app.audit_engine.ledger_service import cumulative_summary

    summary = cumulative_summary(session, ws.id)
    assert summary["denied_count"] == 1
    assert summary["cumulative_bytes"] == 0
    from app.audit_engine.service import verify_chain

    assert verify_chain(session) == (True, None)
    session.close()


def test_openai_compatible_adapter_sends_exact_body_via_mock_transport() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = request.content
        captured["auth"] = request.headers.get("Authorization")
        return httpx.Response(
            200,
            json={
                "model": "openai/gpt-oss-20b",
                "choices": [{"message": {"content": "mock response"}}],
                "usage": {"total_tokens": 4},
            },
        )

    adapter = OpenAICompatibleProvider(name="groq", transport=httpx.MockTransport(handler))
    request = _request()
    body = adapter.serialize_payload(request)
    response = adapter.complete(request, api_key="fixture-key", payload_bytes=body)
    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["body"] == body
    assert captured["auth"] == "Bearer fixture-key"
    assert response.text == "mock response"


def test_adapter_includes_bounded_reasoning_effort() -> None:
    adapter = OpenAICompatibleProvider(name="groq")
    with_effort = ProviderRequest(
        provider="groq",
        model="openai/gpt-oss-20b",
        agent="security_analysis",
        task="review",
        system_prompt="review only",
        user_content="sanitized",
        reasoning_effort="low",
    )
    payload = json.loads(adapter.serialize_payload(with_effort))
    assert payload["reasoning_effort"] == "low"

    # Absent effort must not send the field, so the provider default applies.
    without_effort = ProviderRequest(
        provider="groq",
        model="openai/gpt-oss-20b",
        agent="security_analysis",
        task="review",
        system_prompt="review only",
        user_content="sanitized",
    )
    assert "reasoning_effort" not in json.loads(adapter.serialize_payload(without_effort))


def test_adapter_rejects_non_allowlisted_provider() -> None:
    with pytest.raises(ValueError, match="provider_not_allowlisted"):
        OpenAICompatibleProvider(name="attacker")


def test_adapter_rejects_changed_payload_bytes() -> None:
    adapter = OpenAICompatibleProvider(
        name="groq",
        transport=httpx.MockTransport(lambda _: httpx.Response(200)),
    )
    with pytest.raises(
        ProviderUnavailableError, match="provider_payload_serialization_mismatch"
    ):
        adapter.complete(_request(), api_key="fixture", payload_bytes=b"changed")


def test_approval_signature_binds_exact_challenge() -> None:
    private = Ed25519PrivateKey.generate()
    public_b64 = base64.b64encode(
        private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    ).decode()
    now = datetime.now(UTC)
    approval = Approval(
        id="a1",
        workspace_id="w1",
        workspace_mode="controlled_external",
        classification="internal",
        provider="groq",
        agent="security_analysis",
        task="review",
        policy_version=engine.POLICY_VERSION,
        payload_hash="a" * 64,
        nonce="nonce",
        decision="pending",
        created_at=now,
        expires_at=now + timedelta(minutes=5),
        detail_json="{}",
    )
    message = approval_challenge(approval)
    signature_b64 = base64.b64encode(private.sign(message)).decode()
    proof_hash = verify_approval_signature(public_b64, signature_b64, message)
    assert len(proof_hash) == 64
    with pytest.raises(ValueError, match="approval_signature_invalid"):
        verify_approval_signature(public_b64, signature_b64, message + b"changed")


def test_approval_rejects_changed_workspace_classification() -> None:
    now = datetime.now(UTC)
    approval = Approval(
        id="a1",
        workspace_id="w1",
        workspace_mode="controlled_external",
        classification="internal",
        provider="groq",
        agent="security_analysis",
        task="review",
        policy_version=engine.POLICY_VERSION,
        payload_hash="a" * 64,
        nonce="nonce",
        decision="approved",
        proof_hash="b" * 64,
        created_at=now,
        expires_at=now + timedelta(minutes=5),
        detail_json="{}",
    )
    result = is_valid(
        approval,
        workspace_id="w1",
        workspace_mode="controlled_external",
        classification="public",
        provider="groq",
        agent="security_analysis",
        task="review",
        policy_version=engine.POLICY_VERSION,
        payload_hash="a" * 64,
    )
    assert result == (False, "approval_classification_changed")


def test_approval_rejected_after_workspace_mode_or_classification_change(
    client, app, workspace, monkeypatch
) -> None:
    """An approval is bound to the workspace's mode/classification at preview time.

    Changing either through PATCH invalidates any approval made before the change,
    so an old authorization cannot be replayed under looser settings.
    """
    from datetime import timedelta

    from app.provider_gateway.approval_service import create_approval, is_valid

    session = app.state.db.session_factory()
    ws = session.get(Workspace, workspace["id"])
    ws.mode = "controlled_external"
    ws.classification = "internal"
    session.commit()

    approval = create_approval(
        session,
        workspace_id=ws.id,
        workspace_mode=ws.mode,
        classification=ws.classification,
        provider="groq",
        agent="architecture_analysis",
        task="review",
        policy_version=engine.POLICY_VERSION,
        payload_hash="a" * 64,
        ttl=timedelta(minutes=5),
    )
    approval.decision = "approved"
    approval.proof_hash = "proof"
    session.commit()

    def check() -> tuple[bool, str]:
        # Read the workspace through a fresh session so the PATCH committed by
        # the API (a different session) is visible.
        current_session = app.state.db.session_factory()
        try:
            current = current_session.get(Workspace, workspace["id"])
            return is_valid(
                approval,
                workspace_id=current.id,
                workspace_mode=current.mode,
                classification=current.classification,
                provider="groq",
                agent="architecture_analysis",
                task="review",
                policy_version=engine.POLICY_VERSION,
                payload_hash="a" * 64,
            )
        finally:
            current_session.close()

    assert check() == (True, "ok")

    # Loosen the mode; the approval no longer binds.
    assert (
        client.patch(f"/api/v1/workspaces/{ws.id}", json={"mode": "strict_local"}).status_code
        == 200
    )
    assert check() == (False, "approval_workspace_mode_changed")

    # Restore the mode and lower the classification; the approval is invalid again.
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws.id}",
            json={"mode": "controlled_external", "classification": "public"},
        ).status_code
        == 200
    )
    assert check() == (False, "approval_classification_changed")
    session.close()


def test_gateway_transmits_once_only_with_all_controls(client, app, workspace) -> None:
    session = app.state.db.session_factory()
    ws = session.get(Workspace, workspace["id"])
    ws.mode = "controlled_external"
    ws.classification = "internal"
    session.commit()
    request = _request()
    adapter = CountingAdapter()
    payload_bytes = adapter.serialize_payload(request)
    digest = hashlib.sha256(payload_bytes).hexdigest()
    approval = create_approval(
        session,
        workspace_id=ws.id,
        workspace_mode=ws.mode,
        classification=ws.classification,
        provider=request.provider,
        agent=request.agent,
        task=request.task,
        policy_version=engine.POLICY_VERSION,
        payload_hash=digest,
        ttl=timedelta(minutes=5),
    )
    approval.decision = "approved"
    approval.proof_hash = "proof-hash"
    session.commit()

    credentials = InMemoryCredentialStore()
    credentials.set("groq", "test-key")
    enabled_settings = app.state.settings.model_copy(update={"external_egress_enabled": True})
    context = _context(ws, egress=True)

    response = transmit(
        session,
        workspace=ws,
        request=request,
        payload_bytes=payload_bytes,
        context=context,
        approval_id=approval.id,
        adapter=adapter,
        credentials=credentials,
        credential_name="groq",
        settings=enabled_settings,
    )
    assert response.text == "safe answer"
    assert adapter.calls == 1
    from app.audit_engine.ledger_service import cumulative_summary

    summary = cumulative_summary(session, ws.id)
    assert summary["allowed_count"] == 1
    assert summary["cumulative_bytes"] == len(payload_bytes)

    # Same approval is consumed; second attempt is blocked before adapter call.
    with pytest.raises(EgressBlockedError):
        transmit(
            session,
            workspace=ws,
            request=request,
            payload_bytes=payload_bytes,
            context=context,
            approval_id=approval.id,
            adapter=adapter,
            credentials=credentials,
            credential_name="groq",
            settings=enabled_settings,
        )
    assert adapter.calls == 1
    summary = cumulative_summary(session, ws.id)
    assert summary["denied_count"] == 1
    from app.audit_engine.service import verify_chain

    assert verify_chain(session) == (True, None)
    session.close()
