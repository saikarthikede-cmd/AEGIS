"""Policy endpoints: inspect and dry-run the deterministic disclosure policy.

``/policies/evaluate`` is a **dry run**. It computes and returns the exact
decision a real disclosure would receive, but performs no transmission and no
network I/O. The gateway (Phase 4) will re-run the same ``evaluate`` function at
send time.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import SessionDep, require_token
from app.core.exceptions import NotFoundError
from app.policy_engine import engine
from app.policy_engine.contracts import Classification, DisclosureRequest
from app.policy_engine.schemas import (
    PolicyEvaluateOut,
    PolicyEvaluateRequest,
    PolicyInfoOut,
)
from app.workspace import service as workspace_service

router = APIRouter(
    prefix="/policies",
    tags=["policy"],
    dependencies=[Depends(require_token)],
)


@router.get("", response_model=PolicyInfoOut)
def get_policy() -> PolicyInfoOut:
    return PolicyInfoOut(
        policy_version=engine.POLICY_VERSION,
        allowed_providers=sorted(engine.ALLOWED_PROVIDERS),
        allowed_agents=sorted(engine.ALLOWED_AGENTS),
        default="deny",
    )


@router.post("/evaluate", response_model=PolicyEvaluateOut)
def evaluate_policy(
    payload: PolicyEvaluateRequest, session: SessionDep
) -> PolicyEvaluateOut:
    workspace = workspace_service.get_workspace(session, payload.workspace_id)
    if workspace is None:
        raise NotFoundError("Workspace not found")

    payload_hash = (
        engine.canonical_payload_hash(payload.payload.encode("utf-8"))
        if payload.payload is not None
        else None
    )
    request = DisclosureRequest(
        mode=workspace.mode,
        classification=Classification(workspace.classification),
        provider=payload.provider,
        agent=payload.agent,
        task=payload.task,
        payload_hash=payload_hash,
        approval_hash=payload.approval_hash,
        policy_version=engine.POLICY_VERSION,
        sanitized=payload.sanitized,
        has_residual_secrets=payload.residual_secrets,
    )
    decision = engine.evaluate(request)
    return PolicyEvaluateOut(
        decision=decision.decision.value,
        allowed=decision.allowed,
        reason=decision.reason,
        matched_rules=list(decision.matched_rules),
        policy_version=decision.policy_version,
        classification=workspace.classification,
        mode=workspace.mode,
        payload_hash=payload_hash,
    )
