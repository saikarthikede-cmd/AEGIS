"""Audit service: append-only, hash-chained metadata events.

Concurrency: a row's chain hash is only durable once its transaction commits, so
two writers that both read the same tail would fork the chain. App-managed SQLite
sessions are serialized in :mod:`app.core.database` (one transaction at a time
within the process), which makes the tail read + append atomic with respect to
other writers. AEGIS is single-process by design (see KNOWN_LIMITATIONS).
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit_engine.models import AuditEvent, compute_entry_hash
from app.core.logging import redact

logger = logging.getLogger(__name__)

GENESIS_HASH = "0" * 64


def _iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.isoformat()


def record_event(
    session: Session,
    event_type: str,
    *,
    actor: str = "local_user",
    workspace_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append an audit event to the chain.

    The caller owns the transaction. Payloads are redacted defensively and are
    expected to contain identifiers and hashes, never raw confidential data.
    """
    last = session.execute(
        select(AuditEvent).order_by(AuditEvent.seq.desc()).limit(1)
    ).scalar_one_or_none()
    prev_hash = last.entry_hash if last else GENESIS_HASH

    occurred_at = datetime.now(UTC)
    payload_json = redact(json.dumps(payload or {}, sort_keys=True, default=str))
    event_id = __import__("uuid").uuid4().hex

    entry_hash = compute_entry_hash(
        event_id=event_id,
        occurred_at=_iso(occurred_at),
        event_type=event_type,
        actor=actor,
        workspace_id=workspace_id,
        payload_json=payload_json,
        prev_hash=prev_hash,
    )

    audit_event = AuditEvent(
        id=event_id,
        occurred_at=occurred_at,
        event_type=event_type,
        actor=actor,
        workspace_id=workspace_id,
        payload_json=payload_json,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
    )
    session.add(audit_event)
    session.flush()
    return audit_event


def verify_chain(session: Session) -> tuple[bool, int | None]:
    """Verify the stored chain. Returns ``(ok, first_bad_seq)``."""
    previous = GENESIS_HASH
    for record in session.execute(select(AuditEvent).order_by(AuditEvent.seq.asc())).scalars():
        expected = compute_entry_hash(
            event_id=record.id,
            occurred_at=_iso(record.occurred_at),
            event_type=record.event_type,
            actor=record.actor,
            workspace_id=record.workspace_id,
            payload_json=record.payload_json,
            prev_hash=previous,
        )
        if record.prev_hash != previous or record.entry_hash != expected:
            return False, record.seq
        previous = record.entry_hash
    return True, None


def list_events(
    session: Session,
    *,
    workspace_id: str | None = None,
    event_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[AuditEvent], int]:
    """Return a page of audit events (newest first) and the total match count.

    Read-only. Payloads are metadata only; the service already redacts secrets
    before persisting them.
    """
    filters = []
    if workspace_id:
        filters.append(AuditEvent.workspace_id == workspace_id)
    if event_type:
        filters.append(AuditEvent.event_type == event_type)

    total = session.execute(
        select(func.count()).select_from(AuditEvent).where(*filters)
    ).scalar_one()

    events = list(
        session.execute(
            select(AuditEvent)
            .where(*filters)
            .order_by(AuditEvent.seq.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return events, int(total)
