"""User-scoped draft cache and persistent daily drafting call quotas."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AgentDraftCache(Base):
    __tablename__ = "agent_draft_cache"
    __table_args__ = (
        UniqueConstraint("user_id", "cache_key", name="uq_agent_draft_user_cache_key"),
        Index("ix_agent_draft_content_hash", "user_id", "content_hash"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    internship_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("internships.id", ondelete="CASCADE"), nullable=False
    )
    resume_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    cache_key: Mapped[str] = mapped_column(String(96), nullable=False)
    cacheable: Mapped[bool] = mapped_column(Boolean, nullable=False)
    result: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    retrieved_chunk_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class AgentDailyUsage(Base):
    __tablename__ = "agent_daily_usage"
    __table_args__ = (
        CheckConstraint("call_count >= 0", name="ck_agent_daily_usage_nonnegative"),
    )

    scope: Mapped[str] = mapped_column(String(80), primary_key=True)
    usage_day: Mapped[date] = mapped_column(Date, primary_key=True)
    call_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
