"""Postgres full-text and pgvector index for postings and reviewed resume evidence."""

import uuid
from datetime import UTC, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


@compiles(Vector, "sqlite")
def _compile_vector_for_sqlite(type_: Vector, compiler: object, **kwargs: object) -> str:
    del type_, compiler, kwargs
    return "TEXT"


@compiles(TSVECTOR, "sqlite")
def _compile_tsvector_for_sqlite(
    type_: TSVECTOR,
    compiler: object,
    **kwargs: object,
) -> str:
    del type_, compiler, kwargs
    return "TEXT"


class RetrievalChunk(Base):
    """Source-labeled chunk used by keyword, dense, and hybrid retrieval."""

    __tablename__ = "retrieval_chunks"
    __table_args__ = (
        CheckConstraint(
            "(source_type = 'posting' AND internship_id IS NOT NULL "
            "AND evidence_item_id IS NULL AND user_id IS NULL) OR "
            "(source_type = 'resume' AND evidence_item_id IS NOT NULL "
            "AND internship_id IS NULL AND user_id IS NOT NULL AND resume_id IS NOT NULL)",
            name="ck_retrieval_chunk_source_owner",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    internship_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("internships.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    resume_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("resumes.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    evidence_item_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("evidence_items.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    section_label: Mapped[str] = mapped_column(String(160), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    search_vector: Mapped[str | None] = mapped_column(TSVECTOR, nullable=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(384), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
