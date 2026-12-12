"""Add duration and deadline fields to internships.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("internships", sa.Column("duration", sa.String(length=100), nullable=True))
    op.add_column("internships", sa.Column("deadline", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("internships", "deadline")
    op.drop_column("internships", "duration")
