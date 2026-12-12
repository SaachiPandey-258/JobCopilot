"""Onboarding & user preferences ORM model."""

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UserPreferences(Base):
    """User internship search preferences collected in onboarding and Settings."""

    __tablename__ = "preferences"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    roles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    locations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    open_to_remote: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    open_to_relocate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    min_stipend_inr_month: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    include_undisclosed_stipend: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
