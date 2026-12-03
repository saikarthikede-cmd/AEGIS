"""Audit service: append-only, hash-chained metadata events."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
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

    event = AuditEvent(
        id=event_id,
        occurred_at=occurred_at,
        event_type=event_type,
        actor=actor,
        workspace_id=workspace_id,
        payload_json=payload_json,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
    )
    session.add(event)
    session.flush()
    return event


def verify_chain(session: Session) -> tuple[bool, int | None]:
    """Verify the stored chain. Returns ``(ok, first_bad_seq)``."""
    previous = GENESIS_HASH
    for event in session.execute(select(AuditEvent).order_by(AuditEvent.seq.asc())).scalars():
        expected = compute_entry_hash(
            event_id=event.id,
            occurred_at=_iso(event.occurred_at),
            event_type=event.event_type,
            actor=event.actor,
            workspace_id=event.workspace_id,
            payload_json=event.payload_json,
            prev_hash=previous,
        )
        if event.prev_hash != previous or event.entry_hash != expected:
            return False, event.seq
        previous = event.entry_hash
    return True, None
