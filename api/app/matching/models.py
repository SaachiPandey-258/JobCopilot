"""Per-user saved, hidden, and feedback state for internship feed entries."""

from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UserInternshipAction(Base):
    __tablename__ = "user_internship_actions"
    __table_args__ = (
        CheckConstraint(
            "feedback IS NULL OR feedback IN ('relevant', 'not_relevant')",
            name="ck_user_internship_action_feedback",
        ),
    )

    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    internship_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("internships.id", ondelete="CASCADE"),
        primary_key=True,
    )
    saved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    feedback: Mapped[Literal["relevant", "not_relevant"] | None] = mapped_column(
        String(16), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
