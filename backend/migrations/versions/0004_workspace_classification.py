"""workspaces.classification

Revision ID: 0004_workspace_classification
Revises: 0003_document_chunks
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_workspace_classification"
down_revision: str | None = "0003_document_chunks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "workspaces",
        sa.Column(
            "classification",
            sa.String(length=32),
            nullable=False,
            server_default="protected",
        ),
    )


def downgrade() -> None:
    op.drop_column("workspaces", "classification")
