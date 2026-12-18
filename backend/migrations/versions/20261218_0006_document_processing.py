"""Documents: when processing finished, and why it failed

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-18

Both columns are filled in by the worker (step 2.2). They allow NULL, so the
documents already uploaded need no value.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("processed_at", sa.DateTime(timezone=True)))
    op.add_column("documents", sa.Column("error", sa.String(500)))


def downgrade() -> None:
    op.drop_column("documents", "error")
    op.drop_column("documents", "processed_at")
