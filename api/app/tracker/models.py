"""User-owned application cards and status history."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

_STATUSES_SQL = (
    "'Saved', 'Applied', 'Online Assessment', 'Interview', "
    "'Offer', 'Rejected', 'Withdrawn'"
)


class TrackerCard(Base):
    __tablename__ = "tracker_cards"
    __table_args__ = (
        UniqueConstraint("user_id", "internship_id", name="uq_tracker_user_internship"),
        CheckConstraint(
            f"status IN ({_STATUSES_SQL})",
            name="ck_tracker_card_status",
        ),
        Index("ix_tracker_cards_user_status_position", "user_id", "status", "position"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    internship_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("internships.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str] = mapped_column(String(200), nullable=False)
    deadline: Mapped[str | None] = mapped_column(String(100), nullable=True)
    url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="Saved", nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resume_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True
    )
    applied_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_step_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    fit_note_claims: Mapped[list[dict[str, object]] | None] = mapped_column(
        JSON, nullable=True
    )
    resume_emphasis: Mapped[list[dict[str, object]] | None] = mapped_column(
        JSON, nullable=True
    )
    draft_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class TrackerStatusHistory(Base):
    __tablename__ = "tracker_status_history"
    __table_args__ = (
        CheckConstraint(
            f"from_status IS NULL OR from_status IN ({_STATUSES_SQL})",
            name="ck_tracker_history_from_status",
        ),
        CheckConstraint(
            f"to_status IN ({_STATUSES_SQL})",
            name="ck_tracker_history_to_status",
        ),
        Index(
            "ix_tracker_history_user_card_changed",
            "user_id",
            "card_id",
            "changed_at",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    card_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tracker_cards.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
