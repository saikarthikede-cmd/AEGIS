"""cumulative disclosure ledger

Revision ID: 0010_disclosure_ledger
Revises: 0009_task_runs
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_disclosure_ledger"
down_revision: str | None = "0009_task_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "disclosure_ledger",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("agent", sa.String(length=64), nullable=False),
        sa.Column("task", sa.String(length=120), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("payload_bytes", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.String(length=80), nullable=False),
        sa.Column("policy_version", sa.String(length=16), nullable=False),
        sa.Column("cumulative_bytes", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_disclosure_ledger_workspace_id", "disclosure_ledger", ["workspace_id"]
    )
    op.create_index(
        "ix_disclosure_ledger_occurred_at", "disclosure_ledger", ["occurred_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_disclosure_ledger_occurred_at", table_name="disclosure_ledger")
    op.drop_index("ix_disclosure_ledger_workspace_id", table_name="disclosure_ledger")
    op.drop_table("disclosure_ledger")
