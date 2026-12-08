"""Cumulative disclosure ledger (metadata only).

Every attempted disclosure through the gateway is recorded here — allowed or
denied — so AEGIS can (a) give an operator a cumulative, reviewable history and
(b) enforce an anti-mosaic bound (policy rule R11): repeated small disclosures
cannot add up to a large cumulative leak.

Rows never store payload content, only the canonical hash and its size. The
workspace-scoped running total (``cumulative_bytes``) is computed at write time
from an app-managed session, which is serialized (one writer at a time), so the
total cannot race.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class DisclosureRecord(Base):
    __tablename__ = "disclosure_ledger"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    agent: Mapped[str] = mapped_column(String(64), nullable=False)
    task: Mapped[str] = mapped_column(String(120), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)  # allowed | denied
    reason: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    policy_version: Mapped[str] = mapped_column(String(16), nullable=False)
    # Running total of allowed payload_bytes for this workspace at write time.
    cumulative_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
