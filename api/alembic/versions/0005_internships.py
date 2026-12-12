"""Add internship postings table.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "internships",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=False),
        sa.Column("company", sa.String(length=200), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("skills", sa.JSON(), nullable=False),
        sa.Column("requirements", sa.JSON(), nullable=False),
        sa.Column("stipend_inr_month", sa.Integer(), nullable=True),
        sa.Column("stipend_disclosed", sa.Boolean(), nullable=False),
        sa.Column("remote", sa.Boolean(), nullable=False),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_internship", sa.Boolean(), nullable=False),
        sa.Column("dedupe_hash", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source", "source_id", name="uq_internship_source_id"),
        sa.UniqueConstraint("dedupe_hash", name="uq_internship_dedupe_hash"),
    )
    op.create_index("ix_internships_source", "internships", ["source"], unique=False)
    op.create_index("ix_internships_is_internship", "internships", ["is_internship"], unique=False)
    op.create_index("ix_internships_dedupe_hash", "internships", ["dedupe_hash"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_internships_dedupe_hash", table_name="internships")
    op.drop_index("ix_internships_is_internship", table_name="internships")
    op.drop_index("ix_internships_source", table_name="internships")
    op.drop_table("internships")
