"""API routes for local previews and Tauri-signed human approvals.

No route in this module transmits data. The preview is shown locally; approval
requires an Ed25519 signature produced inside the Tauri process after explicit
user action. External transmission remains disabled by default.
"""

from __future__ import annotations

import base64

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.dependencies import BlobFactoryDep, SessionDep, SettingsDep, require_token
from app.audit_engine.service import record_event
from app.config import Settings
from app.core.exceptions import AegisError, ConflictError
from app.local_intelligence.contracts import IndexIntegrityError, ModelUnavailableError
from app.local_intelligence.embeddings import FastEmbedProvider, get_cached_embedder
from app.orchestrator.agents import get_agent
from app.orchestrator.task_service import finish_task, start_task
from app.policy_engine import engine
from app.provider_gateway.approval_service import (
    approve_with_proof,
    find_approval,
    reject_pending,
)
from app.provider_gateway.approval_signatures import (
    approval_challenge,
    verify_approval_signature,
)
from app.provider_gateway.contracts import EgressBlockedError
from app.provider_gateway.execution import execute_approved_preview
from app.provider_gateway.preview_service import create_preview
from app.provider_gateway.registry import get_provider
from app.provider_gateway.schemas import (
    ApprovalOut,
    ApproveRequest,
    ExecutionOut,
    PreviewRequest,
    PreviewResponse,
    RegisterDesktopKeyRequest,
)
from app.workspace import service as workspace_service

router = APIRouter(
    prefix="/approvals",
    tags=["approvals"],
    dependencies=[Depends(require_token)],
)


def _error(code: str, message: str, status_code: int) -> AegisError:
    error = AegisError(message)
    error.code = code
    error.status_code = status_code
    return error


def _get_embedder(settings: Settings) -> FastEmbedProvider:
    try:
        if settings.mock_embeddings:
            from app.local_intelligence.test_embeddings import DeterministicTestEmbedder

            return DeterministicTestEmbedder()  # type: ignore[return-value]
        return get_cached_embedder(
            settings.effective_embedding_cache,
            model_name=settings.embedding_model,
        )
    except (ValueError, ModelUnavailableError) as exc:
        raise _error(
            "embedding_model_unavailable",
            "Local embedding model is unavailable; provision it explicitly.",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc


@router.post("/desktop-key", status_code=status.HTTP_204_NO_CONTENT)
def register_desktop_approval_key(
    payload: RegisterDesktopKeyRequest,
    request: Request,
) -> Response:
    """Register one Tauri process's ephemeral Ed25519 verification key.

    Re-registering the same key is idempotent; attempting to replace it is denied.
    The backend forgets the key at process restart. No private key is sent here.
    """
    try:
        raw = base64.b64decode(payload.public_key, validate=True)
    except ValueError as exc:
        raise _error("invalid_desktop_key", "Invalid desktop key", 422) from exc
    if len(raw) != 32:
        raise _error("invalid_desktop_key", "Invalid desktop key", 422)
    current = getattr(request.app.state, "desktop_approval_public_key", None)
    if current is not None and current != payload.public_key:
        raise ConflictError("Desktop approval key is already registered")
    request.app.state.desktop_approval_public_key = payload.public_key
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/preview", response_model=PreviewResponse)
def create_approval_preview(
    payload: PreviewRequest,
    session: SessionDep,
    blobs: BlobFactoryDep,
    settings: SettingsDep,
) -> PreviewResponse:
    workspace = workspace_service.get_workspace(session, payload.workspace_id)
    agent = get_agent(payload.agent)
    if agent is None:
        raise _error("agent_not_allowlisted", "Agent is not allowlisted", 422)
    try:
        adapter = get_provider(payload.provider)
        embedder = _get_embedder(settings)
        from app.core.app_settings import effective_egress_enabled
        from app.provider_gateway.provider_settings import (
            provider_model,
            reasoning_effort_for,
        )

        result = create_preview(
            session,
            workspace,
            query=payload.query,
            provider=payload.provider,
            agent=agent.name,
            task=payload.task,
            system_prompt=agent.system_prompt,
            model=provider_model(session, payload.provider),
            limit=payload.limit,
            max_tokens=payload.max_tokens,
            completion_tokens=payload.completion_tokens,
            reasoning_effort=reasoning_effort_for(settings, payload.provider),
            policy_version=engine.POLICY_VERSION,
            blobs=blobs,
            embedder=embedder,
            adapter=adapter,
            egress_enabled=effective_egress_enabled(settings, session),
            cumulative_limit_bytes=settings.disclosure_cumulative_limit_bytes,
            extra_masks=payload.extra_masks,
            unmask=payload.unmask,
        )
    except IndexIntegrityError as exc:
        raise _error("workspace_index_unavailable", "Rebuild the workspace index", 409) from exc
    challenge_b64 = None
    if result["approval_id"]:
        approval = find_approval(session, str(result["approval_id"]))
        challenge_b64 = base64.b64encode(approval_challenge(approval)).decode("ascii")
    return PreviewResponse(**result, challenge_b64=challenge_b64)


@router.post("/{approval_id}/approve", response_model=ApprovalOut)
def approve_preview(
    approval_id: str,
    payload: ApproveRequest,
    request: Request,
    session: SessionDep,
) -> ApprovalOut:
    """Approve a pending preview only with a valid Tauri Ed25519 signature."""
    public_key = getattr(request.app.state, "desktop_approval_public_key", None)
    if not public_key:
        raise _error(
            "desktop_approval_not_registered",
            "Desktop approval channel is unavailable",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    approval = find_approval(session, approval_id)
    try:
        proof_hash = verify_approval_signature(
            public_key,
            payload.signature_b64,
            approval_challenge(approval),
        )
        approved = approve_with_proof(session, approval_id, proof_hash)
    except ValueError as exc:
        raise _error("approval_signature_invalid", "Approval signature is invalid", 403) from exc
    record_event(
        session,
        "approval.approved",
        workspace_id=approved.workspace_id,
        payload={
            "approval_id": approved.id,
            "provider": approved.provider,
            "agent": approved.agent,
            "task": approved.task,
            "payload_hash": approved.payload_hash,
            "policy_version": approved.policy_version,
            "expires_at": approved.expires_at.isoformat(),
        },
    )
    session.commit()
    return ApprovalOut(
        approval_id=approved.id,
        decision=approved.decision,
        expires_at=approved.expires_at.isoformat(),
        payload_hash=approved.payload_hash,
        policy_version=approved.policy_version,
    )


@router.post("/{approval_id}/execute", response_model=ExecutionOut)
def execute_preview(
    approval_id: str,
    session: SessionDep,
    blobs: BlobFactoryDep,
    settings: SettingsDep,
    request: Request,
) -> ExecutionOut:
    approval = find_approval(session, approval_id)
    workspace = workspace_service.get_workspace(session, approval.workspace_id)
    from app.provider_gateway.provider_settings import provider_model

    run = start_task(
        session,
        workspace_id=workspace.id,
        approval_id=approval.id,
        agent=approval.agent,
        task=approval.task,
        provider=approval.provider,
        model=provider_model(session, approval.provider),
        payload_hash=approval.payload_hash,
    )
    record_event(
        session,
        "task.started",
        workspace_id=workspace.id,
        payload={
            "task_id": run.id,
            "approval_id": approval.id,
            "agent": approval.agent,
            "task": approval.task,
            "provider": approval.provider,
            "payload_hash": approval.payload_hash,
        },
    )
    session.commit()
    try:
        result = execute_approved_preview(
            session,
            workspace=workspace,
            approval_id=approval_id,
            blobs=blobs,
            credentials=request.app.state.credentials,
            settings=settings,
        )
    except EgressBlockedError as exc:
        code = str(exc)
        status_code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if "disabled" in code or "credential" in code
            else status.HTTP_403_FORBIDDEN
        )
        finish_task(
            session,
            run,
            status="blocked",
            error_code=code,
        )
        record_event(
            session,
            "task.blocked",
            workspace_id=workspace.id,
            payload={"task_id": run.id, "approval_id": approval.id, "error_code": code},
        )
        session.commit()
        raise _error(
            "egress_blocked",
            "External request blocked by AEGIS controls",
            status_code,
        ) from exc
    except Exception as exc:
        # Never persist exception messages: they may contain provider details.
        session.rollback()
        current_run = session.get(type(run), run.id)
        if current_run is not None:
            finish_task(
                session,
                current_run,
                status="failed",
                error_code=type(exc).__name__,
            )
            record_event(
                session,
                "task.failed",
                workspace_id=workspace.id,
                payload={
                    "task_id": current_run.id,
                    "approval_id": approval.id,
                    "error_code": type(exc).__name__,
                },
            )
            session.commit()
        raise

    result_id = str(result["result_id"])
    finish_task(
        session,
        run,
        status="completed",
        result_id=result_id,
        result_status=str(result.get("status", "suggested")),
    )
    record_event(
        session,
        "task.completed",
        workspace_id=workspace.id,
        payload={
            "task_id": run.id,
            "approval_id": approval.id,
            "result_id": result_id,
            "result_status": result.get("status"),
            "payload_hash": approval.payload_hash,
        },
    )
    session.commit()
    result["task_id"] = run.id
    return ExecutionOut.model_validate(result)


@router.post("/{approval_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
def reject_preview(approval_id: str, session: SessionDep) -> Response:
    try:
        rejected = reject_pending(session, approval_id)
    except ValueError as exc:
        raise ConflictError("Approval is no longer pending") from exc
    record_event(
        session,
        "approval.rejected",
        workspace_id=rejected.workspace_id,
        payload={"approval_id": rejected.id, "payload_hash": rejected.payload_hash},
    )
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
