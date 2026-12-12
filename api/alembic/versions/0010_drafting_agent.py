"""Add user-scoped drafting cache, daily quota, and tracker attachments.

Revision ID: 0010
Revises: 0009
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_draft_cache",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("internship_id", sa.String(length=36), nullable=False),
        sa.Column("resume_id", sa.String(length=36), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("cache_key", sa.String(length=96), nullable=False),
        sa.Column("cacheable", sa.Boolean(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("retrieved_chunk_ids", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["internship_id"], ["internships.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "cache_key", name="uq_agent_draft_user_cache_key"),
    )
    op.create_index(
        "ix_agent_draft_content_hash",
        "agent_draft_cache",
        ["user_id", "content_hash"],
    )
    op.create_table(
        "agent_daily_usage",
        sa.Column("scope", sa.String(length=80), nullable=False),
        sa.Column("usage_day", sa.Date(), nullable=False),
        sa.Column("call_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("call_count >= 0", name="ck_agent_daily_usage_nonnegative"),
        sa.PrimaryKeyConstraint("scope", "usage_day"),
    )
    op.add_column(
        "tracker_cards",
        sa.Column("fit_note_claims", sa.JSON(), nullable=True),
    )
    op.add_column(
        "tracker_cards",
        sa.Column("resume_emphasis", sa.JSON(), nullable=True),
    )
    op.add_column(
        "tracker_cards",
        sa.Column("draft_reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tracker_cards", "draft_reviewed_at")
    op.drop_column("tracker_cards", "resume_emphasis")
    op.drop_column("tracker_cards", "fit_note_claims")
    op.drop_table("agent_daily_usage")
    op.drop_index("ix_agent_draft_content_hash", table_name="agent_draft_cache")
    op.drop_table("agent_draft_cache")
