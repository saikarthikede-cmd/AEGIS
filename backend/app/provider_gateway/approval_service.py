"""Approval service: create, look up and consume hash-bound approvals.

Approvals are created only through a **trusted local** action. In this build that
action is the desktop (Tauri) channel; the local HTTP API deliberately exposes
only *creation of a pending preview*, not silent self-approval of an arbitrary
payload. Consuming an approval is single-use and time-bounded.
"""

from __future__ import annotations

import json
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.provider_gateway.approval_models import DEFAULT_APPROVAL_TTL, Approval


def _utc(value: datetime) -> datetime:
    """SQLite may return naive datetimes despite timezone=True; normalize to UTC."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _utc_naive() -> datetime:
    """Naive UTC now, matching how SQLite stores DateTime(timezone=True) values."""
    return datetime.now(UTC).replace(tzinfo=None)


def approve_with_proof(
    session: Session, approval_id: str, proof_hash: str
) -> Approval:
    """Atomically approve a pending preview after signature verification."""
    now = _utc_naive()
    result = session.execute(
        update(Approval)
        .where(
            Approval.id == approval_id,
            Approval.decision == "pending",
            Approval.expires_at > now,
        )
        .values(decision="approved", proof_hash=proof_hash)
    )
    if result.rowcount != 1:
        raise ValueError("approval_not_pending_or_expired")
    return find_approval(session, approval_id)


def create_approval(
    session: Session,
    *,
    workspace_id: str,
    workspace_mode: str,
    classification: str,
    provider: str,
    agent: str,
    task: str,
    policy_version: str,
    payload_hash: str,
    source_document_ids: list[str] | None = None,
    ttl: timedelta = DEFAULT_APPROVAL_TTL,
) -> Approval:
    """Record a human approval binding the exact payload hash."""
    now = _utc_naive()
    approval = Approval(
        workspace_id=workspace_id,
        workspace_mode=workspace_mode,
        classification=classification,
        provider=provider,
        agent=agent,
        task=task,
        policy_version=policy_version,
        payload_hash=payload_hash,
        source_document_ids=json.dumps(sorted(set(source_document_ids or []))),
        nonce=secrets.token_hex(16),
        decision="pending",
        created_at=now,
        expires_at=now + ttl,
    )
    session.add(approval)
    session.flush()
    return approval


def find_approval(session: Session, approval_id: str) -> Approval:
    approval = session.execute(
        select(Approval).where(Approval.id == approval_id)
    ).scalar_one_or_none()
    if approval is None:
        raise NotFoundError("Approval not found")
    return approval


def is_valid(
    approval: Approval,
    *,
    workspace_id: str,
    workspace_mode: str,
    classification: str,
    provider: str,
    agent: str,
    task: str,
    policy_version: str,
    payload_hash: str,
) -> tuple[bool, str]:
    """Return ``(ok, reason)``. Any mismatch or expiry invalidates the approval."""
    if approval.decision != "approved":
        return False, "approval_not_approved"
    if not approval.proof_hash:
        return False, "approval_proof_missing"
    if approval.consumed_at is not None:
        return False, "approval_already_consumed"
    if _utc(approval.expires_at) <= datetime.now(UTC):
        return False, "approval_expired"
    if approval.workspace_id != workspace_id:
        return False, "approval_workspace_mismatch"
    if approval.workspace_mode != workspace_mode:
        return False, "approval_workspace_mode_changed"
    if approval.classification != classification:
        return False, "approval_classification_changed"
    if approval.provider != provider:
        return False, "approval_provider_mismatch"
    if approval.agent != agent:
        return False, "approval_agent_mismatch"
    if approval.task != task:
        return False, "approval_task_mismatch"
    if approval.policy_version != policy_version:
        return False, "approval_policy_version_mismatch"
    if approval.payload_hash != payload_hash:
        return False, "approval_payload_mismatch"
    return True, "ok"


def revoke_for_workspace(session: Session, workspace_id: str) -> list[str]:
    """Revoke all pending/approved approvals for a workspace. Returns their ids.

    Called on workspace deletion so no stale authorization can outlive the data.
    """
    approvals = list(
        session.execute(
            select(Approval).where(
                Approval.workspace_id == workspace_id,
                Approval.decision.in_(("pending", "approved")),
            )
        ).scalars()
    )
    for approval in approvals:
        approval.decision = "revoked"
    session.flush()
    return [approval.id for approval in approvals]


def revoke_for_document(session: Session, document_id: str) -> list[str]:
    """Revoke pending/approved approvals whose preview referenced a document.

    Returns the revoked approval ids so the caller can destroy their payload blobs.
    """
    approvals = list(
        session.execute(
            select(Approval).where(Approval.decision.in_(("pending", "approved")))
        ).scalars()
    )
    revoked: list[str] = []
    for approval in approvals:
        try:
            ids = json.loads(approval.source_document_ids or "[]")
        except json.JSONDecodeError:
            ids = []
        if document_id in ids:
            approval.decision = "revoked"
            revoked.append(approval.id)
    session.flush()
    return revoked


def revoke_unconsumed(session: Session, *, reason: str) -> list[str]:
    """Revoke every pending or approved-but-unsent approval.

    Called when the company word list changes: a payload preview built against the
    old list may now be under-masked, so no stale authorization may survive. Only
    approvals that have not been sent (``consumed_at`` is null) are revoked, so an
    already-transmitted request is not rewritten. ``reason`` is stored for audit
    traceability; it carries no values.
    """
    approvals = list(
        session.execute(
            select(Approval).where(
                Approval.decision.in_(("pending", "approved")),
                Approval.consumed_at.is_(None),
            )
        ).scalars()
    )
    revoked: list[str] = []
    for approval in approvals:
        approval.decision = "revoked"
        approval.detail_json = json.dumps({"revoked_reason": reason}, sort_keys=True)
        revoked.append(approval.id)
    session.flush()
    return revoked


def reject_pending(session: Session, approval_id: str) -> Approval:
    """Reject a pending approval; approved or consumed records cannot be changed."""
    approval = find_approval(session, approval_id)
    if approval.decision != "pending":
        raise ValueError("approval_not_pending")
    approval.decision = "rejected"
    session.flush()
    return approval


def consume_once(session: Session, approval_id: str) -> None:
    """Atomically consume a valid approval before network I/O.

    Consuming before the provider request guarantees at-most-once transmission even
    if two requests race. If the network call then fails, the approval stays
    consumed and the human must approve a new preview.
    """
    now = _utc_naive()
    result = session.execute(
        update(Approval)
        .where(
            Approval.id == approval_id,
            Approval.decision == "approved",
            Approval.consumed_at.is_(None),
            Approval.expires_at > now,
        )
        .values(consumed_at=now)
    )
    if result.rowcount != 1:
        raise ValueError("approval_already_consumed_or_invalid")
    session.commit()
