"""API schemas for the audit engine (read-only review)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AuditEventOut(BaseModel):
    seq: int
    id: str
    occurred_at: datetime
    event_type: str
    actor: str
    workspace_id: str | None
    payload: dict[str, Any]
    prev_hash: str
    entry_hash: str


class AuditEventList(BaseModel):
    items: list[AuditEventOut]
    total: int
    limit: int
    offset: int


class AuditChainStatus(BaseModel):
    ok: bool
    first_bad_seq: int | None
    event_count: int


class DisclosureOut(BaseModel):
    id: str
    occurred_at: datetime
    provider: str
    agent: str
    task: str
    payload_hash: str
    payload_bytes: int
    decision: str
    reason: str
    policy_version: str
    cumulative_bytes: int


class DisclosureList(BaseModel):
    items: list[DisclosureOut]
    total: int
    limit: int
    offset: int
    summary: dict[str, int]
