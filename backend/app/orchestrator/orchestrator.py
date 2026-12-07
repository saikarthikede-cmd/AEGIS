"""Local orchestrator: manual agent selection, scoped context, gateway only."""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.audit_engine.service import record_event
from app.config import Settings
from app.encrypted_storage.blob_store import BlobStoreFactory
from app.orchestrator.agents import get_agent
from app.policy_engine import engine
from app.policy_engine.contracts import Classification
from app.provider_gateway.approval_service import find_approval
from app.provider_gateway.contracts import EgressBlockedError, ProviderAdapter, ProviderRequest
from app.provider_gateway.credentials import CredentialStore
from app.provider_gateway.gateway import DisclosureContext, transmit
from app.provider_gateway.response_validation import validate_response
from app.provider_gateway.result_broker import store_result
from app.workspace.models import Workspace

logger = logging.getLogger(__name__)


def execute_agent_task(
    session: Session,
    *,
    workspace: Workspace,
    agent_name: str,
    task: str,
    sanitized_context: str,
    provider: str,
    model: str,
    approval_id: str,
    adapter: ProviderAdapter,
    credentials: CredentialStore,
    credential_name: str,
    blobs: BlobStoreFactory,
    policy_version: str,
    residual_secrets: bool,
    settings: Settings,
) -> dict[str, object]:
    """Run one manually selected agent via the sole egress gateway.

    The caller must obtain desktop-mediated human approval for this exact request
    before invoking this function. The gateway re-verifies that approval and
    policy; if anything changed, it blocks. This function never accesses source
    documents, raw originals, or token mappings.
    """
    agent = get_agent(agent_name)
    if agent is None:
        raise EgressBlockedError("agent_not_allowlisted")

    request = ProviderRequest(
        provider=provider,
        model=model,
        agent=agent.name,
        task=task,
        system_prompt=agent.system_prompt,
        user_content=sanitized_context,
    )
    context = DisclosureContext(
        workspace_id=workspace.id,
        mode=workspace.mode,
        classification=Classification(workspace.classification),
        provider=provider,
        agent=agent.name,
        task=task,
        policy_version=policy_version,
        sanitized=True,
        residual_secrets=residual_secrets,
    )
    serialized_payload = adapter.serialize_payload(request)
    digest = engine.canonical_payload_hash(serialized_payload)
    approval = find_approval(session, approval_id)
    # Gateway re-checks approval/policy before transmission; this pre-check
    # exists to provide a stable hash in the response/audit payload.
    if approval.payload_hash != digest:
        raise EgressBlockedError("approval_payload_mismatch")

    response = transmit(
        session,
        workspace=workspace,
        request=request,
        payload_bytes=serialized_payload,
        context=context,
        approval_id=approval_id,
        adapter=adapter,
        credentials=credentials,
        credential_name=credential_name,
        settings=settings,
    )
    validation = validate_response(response.text)
    result_id = store_result(
        blobs=blobs,
        workspace_id=workspace.id,
        task=task,
        agent=agent.name,
        provider=response.provider,
        model=response.model,
        payload_hash=digest,
        text=response.text,
        validation=validation,
    )
    record_event(
        session,
        "result.validated",
        workspace_id=workspace.id,
        payload={
            "result_id": result_id,
            "task": task,
            "agent": agent.name,
            "provider": response.provider,
            "payload_hash": digest,
            "validation_status": validation.status,
            "leak_categories": list(validation.leak_categories),
            "injection_signals": list(validation.injection_signals),
        },
    )
    session.commit()
    logger.info(
        "orchestrator task complete workspace=%s agent=%s provider=%s result=%s validation=%s",
        workspace.id,
        agent.name,
        provider,
        result_id,
        validation.status,
    )
    return {
        "result_id": result_id,
        "payload_hash": digest,
        "validation": {
            "status": validation.status,
            "leak_categories": list(validation.leak_categories),
            "injection_signals": list(validation.injection_signals),
            "notes": list(validation.notes),
        },
    }
