"""Cumulative disclosure ledger service (policy rule R11).

Records every attempted disclosure (allowed or denied) as metadata only and
maintains a per-workspace running byte total so an operator can review cumulative
egress and the policy can bound it (anti-mosaic).

Nothing here transmits: it is a local, append-only record. Payload *content* is
never stored — only the canonical SHA-256 and the payload size.
"""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit_engine.ledger_models import DisclosureRecord

logger = logging.getLogger(__name__)


def workspace_cumulative_bytes(session: Session, workspace_id: str) -> int:
    """Return the running total of *allowed* disclosure bytes for a workspace.

    The cumulative value is monotonic, so MAX avoids relying on timestamps or
    random record IDs to identify the latest row when two writes share a timestamp.
    """
    total = session.execute(
        select(func.max(DisclosureRecord.cumulative_bytes)).where(
            DisclosureRecord.workspace_id == workspace_id
        )
    ).scalar_one_or_none()
    return int(total or 0)


def record_disclosure(
    session: Session,
    *,
    workspace_id: str,
    provider: str,
    agent: str,
    task: str,
    payload_hash: str,
    payload_bytes: int,
    decision: str,
    reason: str,
    policy_version: str,
    note: str | None = None,
) -> DisclosureRecord:
    """Append one disclosure attempt and update the running cumulative total.

    The caller owns the transaction; app-managed sessions are serialized so the
    read-modify-write of ``cumulative_bytes`` cannot race.
    """
    previous = workspace_cumulative_bytes(session, workspace_id)
    payload_size = max(0, int(payload_bytes))
    cumulative = previous + payload_size if decision == "allowed" else previous
    record = DisclosureRecord(
        workspace_id=workspace_id,
        provider=provider,
        agent=agent,
        task=task,
        payload_hash=payload_hash,
        payload_bytes=payload_size,
        decision=decision,
        reason=reason[:80],
        policy_version=policy_version,
        cumulative_bytes=cumulative,
        note=note,
    )
    session.add(record)
    session.flush()
    logger.info(
        "disclosure recorded workspace=%s decision=%s cumulative_bytes=%d",
        workspace_id,
        decision,
        cumulative,
    )
    return record


def list_disclosures(
    session: Session,
    *,
    workspace_id: str,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[DisclosureRecord], int]:
    base = select(DisclosureRecord).where(DisclosureRecord.workspace_id == workspace_id)
    total = session.execute(
        select(func.count())
        .select_from(DisclosureRecord)
        .where(DisclosureRecord.workspace_id == workspace_id)
    ).scalar_one()
    records = list(
        session.execute(
            base.order_by(DisclosureRecord.occurred_at.desc(), DisclosureRecord.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return records, int(total)


def cumulative_summary(session: Session, workspace_id: str) -> dict[str, int]:
    """Return allowed/denied counts and the cumulative allowed byte total."""
    allowed = session.execute(
        select(func.count())
        .select_from(DisclosureRecord)
        .where(
            DisclosureRecord.workspace_id == workspace_id,
            DisclosureRecord.decision == "allowed",
        )
    ).scalar_one()
    denied = session.execute(
        select(func.count())
        .select_from(DisclosureRecord)
        .where(
            DisclosureRecord.workspace_id == workspace_id,
            DisclosureRecord.decision == "denied",
        )
    ).scalar_one()
    return {
        "allowed_count": int(allowed),
        "denied_count": int(denied),
        "cumulative_bytes": workspace_cumulative_bytes(session, workspace_id),
    }
