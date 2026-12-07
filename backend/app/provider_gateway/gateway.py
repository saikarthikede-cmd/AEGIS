"""The gateway: the single controlled egress path.

Order of operations (any failure aborts locally; nothing is sent):

1. Canonicalise the exact payload bytes and compute their SHA-256.
2. Re-run the deterministic policy on the *actual* bytes and context.
3. Verify an unconsumed, unexpired approval bound to that exact hash.
4. Read the provider credential from the OS credential store.
5. Transmit only the approved bytes.
6. Mark the approval consumed and return the (untrusted) response for validation.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.audit_engine.service import record_event
from app.config import Settings
from app.policy_engine import engine
from app.policy_engine.contracts import Classification, DisclosureRequest
from app.provider_gateway.approval_service import (
    consume_once,
    find_approval,
    is_valid,
)
from app.provider_gateway.contracts import (
    EgressBlockedError,
    ProviderAdapter,
    ProviderRequest,
    ProviderResponse,
)
from app.provider_gateway.credentials import CredentialError, CredentialStore
from app.workspace.models import Workspace

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DisclosureContext:
    """The non-payload context a disclosure is bound to."""

    workspace_id: str
    mode: str
    classification: Classification
    provider: str
    agent: str
    task: str
    policy_version: str
    sanitized: bool
    residual_secrets: bool
    egress_enabled: bool = False


def authorize(
    session: Session,
    *,
    workspace: Workspace,
    request: ProviderRequest,
    payload_bytes: bytes,
    context: DisclosureContext,
    approval_id: str,
    adapter: ProviderAdapter,
) -> tuple[str, str, bytes]:
    """Run every pre-send control. Returns digest, approval id, exact bytes."""
    if not context.egress_enabled:
        raise EgressBlockedError("external_egress_disabled")
    if adapter.serialize_payload(request) != payload_bytes:
        raise EgressBlockedError("provider_payload_serialization_mismatch")
    digest = engine.canonical_payload_hash(payload_bytes)

    # 1) Deterministic policy on the exact request.
    decision = engine.evaluate(
        DisclosureRequest(
            mode=context.mode,
            classification=context.classification,
            provider=request.provider,
            agent=request.agent,
            task=request.task,
            payload_hash=digest,
            approval_hash=digest,
            policy_version=context.policy_version,
            sanitized=context.sanitized,
            has_residual_secrets=context.residual_secrets,
        )
    )
    if not decision.allowed:
        raise EgressBlockedError(f"policy_denied:{decision.reason}")

    # 2) A concrete approval must exist and bind the exact bytes.
    approval = find_approval(session, approval_id)
    ok, reason = is_valid(
        approval,
        workspace_id=workspace.id,
        workspace_mode=workspace.mode,
        classification=workspace.classification,
        provider=request.provider,
        agent=request.agent,
        task=request.task,
        policy_version=context.policy_version,
        payload_hash=digest,
    )
    if not ok:
        raise EgressBlockedError(f"approval_rejected:{reason}")

    return digest, approval.id, payload_bytes


def transmit(
    session: Session,
    *,
    workspace: Workspace,
    request: ProviderRequest,
    payload_bytes: bytes,
    context: DisclosureContext,
    approval_id: str,
    adapter: ProviderAdapter,
    credentials: CredentialStore,
    credential_name: str,
    settings: Settings,
) -> ProviderResponse:
    """Authorize then transmit the exact approved bytes. Single-use approval."""
    context = DisclosureContext(
        workspace_id=context.workspace_id,
        mode=context.mode,
        classification=context.classification,
        provider=context.provider,
        agent=context.agent,
        task=context.task,
        policy_version=context.policy_version,
        sanitized=context.sanitized,
        residual_secrets=context.residual_secrets,
        egress_enabled=settings.external_egress_enabled,
    )
    digest, resolved_id, payload_bytes = authorize(
        session,
        workspace=workspace,
        request=request,
        payload_bytes=payload_bytes,
        context=context,
        approval_id=approval_id,
        adapter=adapter,
    )

    try:
        api_key = credentials.get(credential_name)
    except CredentialError as exc:
        raise EgressBlockedError("credential_store_unavailable") from exc
    if not api_key:
        raise EgressBlockedError("provider_credential_missing")

    # Consume atomically and commit the audit event before network I/O. This gives
    # at-most-once behavior and ensures every attempted disclosure has a durable,
    # metadata-only event even if the provider call fails or the process crashes.
    consume_once(session, resolved_id)
    record_event(
        session,
        "provider.request_started",
        workspace_id=workspace.id,
        payload={
            "approval_id": resolved_id,
            "provider": request.provider,
            "agent": request.agent,
            "task": request.task,
            "payload_hash": digest,
        },
    )
    session.commit()
    try:
        response = adapter.complete(
            request,
            api_key=api_key,
            payload_bytes=payload_bytes,
        )
    except Exception:
        # Approval remains consumed. Require a fresh human approval for retry.
        logger.warning(
            "gateway provider request failed after consuming approval workspace=%s provider=%s",
            workspace.id,
            request.provider,
        )
        session.rollback()
        record_event(
            session,
            "provider.request_failed",
            workspace_id=workspace.id,
            payload={
                "approval_id": resolved_id,
                "provider": request.provider,
                "agent": request.agent,
                "task": request.task,
                "payload_hash": digest,
            },
        )
        session.commit()
        raise
    record_event(
        session,
        "provider.response_received",
        workspace_id=workspace.id,
        payload={
            "approval_id": resolved_id,
            "provider": response.provider,
            "model": response.model,
            "agent": request.agent,
            "task": request.task,
            "payload_hash": digest,
            "response_chars": len(response.text),
            "usage": response.usage,
        },
    )
    session.commit()
    logger.info(
        "gateway transmitted workspace=%s provider=%s agent=%s payload_hash=%s",
        workspace.id,
        request.provider,
        request.agent,
        digest,
    )
    return response
