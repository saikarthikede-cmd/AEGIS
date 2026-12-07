"""approval workspace policy context

Revision ID: 0007_approval_context
Revises: 0006_approval_proof
Create Date: 2026-12-04
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_approval_context"
down_revision: str | None = "0006_approval_proof"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("approvals") as batch_op:
        batch_op.add_column(
            sa.Column(
                "workspace_mode",
                sa.String(length=32),
                nullable=False,
                server_default="strict_local",
            )
        )
        batch_op.add_column(
            sa.Column(
                "classification",
                sa.String(length=32),
                nullable=False,
                server_default="protected",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("approvals") as batch_op:
        batch_op.drop_column("classification")
        batch_op.drop_column("workspace_mode")
