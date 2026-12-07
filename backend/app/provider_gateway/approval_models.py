"""Approval records: hash-bound, single-use, expiring human authorizations.

An approval authorizes exactly one disclosure payload. It binds the payload
SHA-256, workspace, provider, agent, task, policy version, and an expiry. Any
material change invalidates it. Approvals are stored as **metadata only** — never
the payload content.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

DEFAULT_APPROVAL_TTL = timedelta(minutes=15)


def utcnow() -> datetime:
    """Naive UTC, matching how SQLite stores DateTime(timezone=True) values.

    Using naive UTC everywhere avoids aware/naive comparison errors and keeps the
    approval challenge string identical between creation, display and verification.
    """
    return datetime.now(UTC).replace(tzinfo=None)


def approval_payload_blob_id(approval_id: str) -> str:
    """Deterministic blob id for an approval's encrypted exact payload."""
    return f"approval:{approval_id}:payload:v1"


class Approval(Base):
    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    workspace_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="strict_local")
    classification: Mapped[str] = mapped_column(String(32), nullable=False, default="protected")
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    agent: Mapped[str] = mapped_column(String(64), nullable=False)
    task: Mapped[str] = mapped_column(String(120), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(16), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    nonce: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    decision: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    proof_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_document_ids: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Reserved for future structured metadata; kept metadata-only.
    detail_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
