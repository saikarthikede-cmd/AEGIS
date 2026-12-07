"""approval proof hash

Revision ID: 0006_approval_proof
Revises: 0005_approvals
Create Date: 2026-12-04
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_approval_proof"
down_revision: str | None = "0005_approvals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("approvals") as batch_op:
        batch_op.add_column(sa.Column("proof_hash", sa.String(length=64), nullable=True))
        batch_op.alter_column(
            "decision",
            existing_type=sa.String(length=16),
            server_default="pending",
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("approvals") as batch_op:
        batch_op.drop_column("proof_hash")
        batch_op.alter_column(
            "decision",
            existing_type=sa.String(length=16),
            server_default="pending",
            existing_nullable=False,
        )
