"""Audit Center endpoints: read-only, metadata-only review of the hash chain.

These routes expose recorded events and a chain-integrity check. They never
return raw document content, secrets or token mappings; audit payloads are
already redacted before persistence.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.dependencies import SessionDep, require_token
from app.audit_engine.models import AuditEvent
from app.audit_engine.schemas import AuditChainStatus, AuditEventList, AuditEventOut
from app.audit_engine.service import list_events, verify_chain

router = APIRouter(
    prefix="/audit",
    tags=["audit"],
    dependencies=[Depends(require_token)],
)


@router.get("/events", response_model=AuditEventList)
def get_events(
    session: SessionDep,
    workspace_id: Annotated[str | None, Query()] = None,
    event_type: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditEventList:
    events, total = list_events(
        session,
        workspace_id=workspace_id,
        event_type=event_type,
        limit=limit,
        offset=offset,
    )
    return AuditEventList(
        items=[
            AuditEventOut(
                seq=event.seq,
                id=event.id,
                occurred_at=event.occurred_at,
                event_type=event.event_type,
                actor=event.actor,
                workspace_id=event.workspace_id,
                payload=event.payload(),
                prev_hash=event.prev_hash,
                entry_hash=event.entry_hash,
            )
            for event in events
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/verify", response_model=AuditChainStatus)
def verify(session: SessionDep) -> AuditChainStatus:
    ok, first_bad_seq = verify_chain(session)
    event_count = session.execute(
        select(func.count()).select_from(AuditEvent)
    ).scalar_one()
    return AuditChainStatus(
        ok=ok,
        first_bad_seq=first_bad_seq,
        event_count=int(event_count),
    )
