"""Execute an approved encrypted preview through the gateway only."""

from __future__ import annotations

import hashlib
import json
import re

from sqlalchemy.orm import Session

from app.config import Settings
from app.core.exceptions import NotFoundError
from app.encrypted_storage.blob_store import BlobStoreFactory
from app.policy_engine.contracts import Classification
from app.privacy_engine.contracts import SECRET_CATEGORIES
from app.privacy_engine.detectors import detect
from app.provider_gateway.approval_service import find_approval
from app.provider_gateway.contracts import EgressBlockedError, ProviderRequest
from app.provider_gateway.credentials import CredentialStore
from app.provider_gateway.gateway import DisclosureContext, transmit
from app.provider_gateway.openai_compatible import OpenAICompatibleProvider
from app.provider_gateway.preview_service import read_pending_payload
from app.provider_gateway.registry import get_provider
from app.provider_gateway.response_validation import validate_response
from app.provider_gateway.result_broker import store_result
from app.workspace.models import Workspace

_PAYLOAD_TOKEN_RE = re.compile(r"\[\[AEGIS:TOKEN:[0-9a-f]{32}\]\]")


def _adapter_for(provider: str, settings: Settings) -> OpenAICompatibleProvider:
    """Return the provider adapter, using an in-process mock when configured.

    ``settings.mock_provider`` is a test-only seam so the real backend can be
    exercised end to end (integration E2E) without any network. It is refused in
    production by a settings validator, and the mock transport never opens a
    socket.
    """
    if settings.mock_provider:
        import json as _json
        import re as _re

        import httpx

        # Test-only: phrases that must never reach the provider. The handler only
        # reports present/absent in the answer; it never echoes or stores a value.
        forbidden = [
            phrase.strip()
            for phrase in (settings.mock_provider_forbid or "").split(",")
            if phrase.strip()
        ]

        def handler(request: httpx.Request) -> httpx.Response:
            body = _json.loads(request.content)
            user_message = body["messages"][-1]["content"]
            # Reference any complete AEGIS token from the payload verbatim. A
            # complete token is never re-flagged as a secret, and restore can
            # resolve it, so this exercises D7 without leaking anything.
            tokens = _re.findall(r"\[\[AEGIS:TOKEN:[0-9a-f]{32}\]\]", user_message)
            reference = f" The local reference {tokens[0]} is the contact." if tokens else ""
            leaked = [phrase for phrase in forbidden if phrase in user_message]
            verdict = "hidden-check: leaked" if leaked else "hidden-check: clean"
            answer = (
                "Synthetic review: the note asks the team to escalate to the "
                "named contact for the review." + reference + " " + verdict
            )
            return httpx.Response(
                200,
                json={
                    "model": "mock-model",
                    "choices": [{"message": {"role": "assistant", "content": answer}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                },
            )

        return OpenAICompatibleProvider(
            name=provider, transport=httpx.MockTransport(handler)
        )
    return get_provider(provider)


def execute_approved_preview(
    session: Session,
    *,
    workspace: Workspace,
    approval_id: str,
    blobs: BlobStoreFactory,
    credentials: CredentialStore,
    settings: Settings,
) -> dict[str, object]:
    """Load the encrypted preview, revalidate it, then transmit if explicitly enabled."""
    approval = find_approval(session, approval_id)
    if approval.workspace_id != workspace.id:
        raise NotFoundError("Approval not found")
    try:
        payload_bytes, preview_metadata = read_pending_payload(blobs, workspace.id, approval_id)
    except Exception as exc:
        raise EgressBlockedError("approval_payload_unavailable") from exc
    digest = hashlib.sha256(payload_bytes).hexdigest()
    if digest != approval.payload_hash or digest != preview_metadata.get("payload_hash"):
        raise EgressBlockedError("approval_payload_mismatch")
    try:
        decoded = json.loads(payload_bytes)
        messages = decoded["messages"]
        if (
            not isinstance(messages, list)
            or len(messages) != 2
            or messages[0].get("role") != "system"
            or messages[1].get("role") != "user"
        ):
            raise ValueError
        request = ProviderRequest(
            provider=approval.provider,
            model=str(decoded["model"]),
            agent=approval.agent,
            task=approval.task,
            system_prompt=str(messages[0]["content"]),
            user_content=str(messages[1]["content"]),
            max_tokens=int(decoded.get("max_completion_tokens", decoded.get("max_tokens", 1024))),
            temperature=float(decoded.get("temperature", 0.0)),
            reasoning_effort=decoded.get("reasoning_effort") or None,
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise EgressBlockedError("approval_payload_invalid") from exc

    residual = any(f.category in SECRET_CATEGORIES for f in detect(request.user_content))
    context = DisclosureContext(
        workspace_id=workspace.id,
        mode=workspace.mode,
        classification=Classification(workspace.classification),
        provider=approval.provider,
        agent=approval.agent,
        task=approval.task,
        policy_version=approval.policy_version,
        sanitized=True,
        residual_secrets=residual,
    )
    adapter = _adapter_for(approval.provider, settings)
    from app.core.app_settings import effective_egress_enabled

    response = transmit(
        session,
        workspace=workspace,
        request=request,
        payload_bytes=payload_bytes,
        context=context,
        approval_id=approval.id,
        adapter=adapter,
        credentials=credentials,
        credential_name=f"aegis:provider:{approval.provider}:api-key",
        settings=settings,
        egress_enabled=effective_egress_enabled(settings, session),
    )
    validation = validate_response(response.text)
    result_id = store_result(
        blobs=blobs,
        workspace_id=workspace.id,
        task=approval.task,
        agent=approval.agent,
        provider=response.provider,
        model=response.model,
        payload_hash=digest,
        text=response.text,
        validation=validation,
        source_refs=preview_metadata.get("source_refs", []),
        payload_tokens=_PAYLOAD_TOKEN_RE.findall(request.user_content),
    )
    return {
        "result_id": result_id,
        "status": validation.status,
        "leak_categories": list(validation.leak_categories),
        "injection_signals": list(validation.injection_signals),
        "notes": list(validation.notes),
    }
