"""Create user-scoped application tracker and status history.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STATUSES_SQL = (
    "'Saved', 'Applied', 'Online Assessment', 'Interview', "
    "'Offer', 'Rejected', 'Withdrawn'"
)


def upgrade() -> None:
    op.create_table(
        "tracker_cards",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("internship_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("company", sa.String(length=200), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False),
        sa.Column("deadline", sa.String(length=100), nullable=True),
        sa.Column("url", sa.String(length=1000), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("resume_id", sa.String(length=36), nullable=True),
        sa.Column("applied_at", sa.Date(), nullable=True),
        sa.Column("next_step_at", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"status IN ({_STATUSES_SQL})", name="ck_tracker_card_status"),
        sa.ForeignKeyConstraint(["internship_id"], ["internships.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "internship_id", name="uq_tracker_user_internship"),
    )
    op.create_index(
        "ix_tracker_cards_user_status_position",
        "tracker_cards",
        ["user_id", "status", "position"],
        unique=False,
    )
    op.create_table(
        "tracker_status_history",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("card_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("from_status", sa.String(length=32), nullable=True),
        sa.Column("to_status", sa.String(length=32), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            f"from_status IS NULL OR from_status IN ({_STATUSES_SQL})",
            name="ck_tracker_history_from_status",
        ),
        sa.CheckConstraint(
            f"to_status IN ({_STATUSES_SQL})",
            name="ck_tracker_history_to_status",
        ),
        sa.ForeignKeyConstraint(["card_id"], ["tracker_cards.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_tracker_history_user_card_changed",
        "tracker_status_history",
        ["user_id", "card_id", "changed_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_tracker_history_user_card_changed", table_name="tracker_status_history")
    op.drop_table("tracker_status_history")
    op.drop_index("ix_tracker_cards_user_status_position", table_name="tracker_cards")
    op.drop_table("tracker_cards")
