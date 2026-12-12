"""Add user-scoped retrieval chunks for postings and reviewed resume evidence.

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import TSVECTOR

from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "retrieval_chunks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("internship_id", sa.String(length=36), nullable=True),
        sa.Column("resume_id", sa.String(length=36), nullable=True),
        sa.Column("evidence_item_id", sa.String(length=36), nullable=True),
        sa.Column("section_label", sa.String(length=160), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("search_vector", TSVECTOR(), nullable=True),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(source_type = 'posting' AND internship_id IS NOT NULL "
            "AND evidence_item_id IS NULL AND user_id IS NULL) OR "
            "(source_type = 'resume' AND evidence_item_id IS NOT NULL "
            "AND internship_id IS NULL AND user_id IS NOT NULL AND resume_id IS NOT NULL)",
            name="ck_retrieval_chunk_source_owner",
        ),
        sa.ForeignKeyConstraint(["evidence_item_id"], ["evidence_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["internship_id"], ["internships.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_retrieval_chunks_user_id", "retrieval_chunks", ["user_id"])
    op.create_index("ix_retrieval_chunks_resume_id", "retrieval_chunks", ["resume_id"])
    op.create_index("ix_retrieval_chunks_internship_id", "retrieval_chunks", ["internship_id"])
    op.create_index(
        "ix_retrieval_chunks_evidence_item_id",
        "retrieval_chunks",
        ["evidence_item_id"],
    )
    op.create_index("ix_retrieval_chunks_content_hash", "retrieval_chunks", ["content_hash"])
    op.create_index(
        "ix_retrieval_chunks_search_vector",
        "retrieval_chunks",
        ["search_vector"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_retrieval_chunks_embedding",
        "retrieval_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_retrieval_chunks_embedding", table_name="retrieval_chunks")
    op.drop_index("ix_retrieval_chunks_search_vector", table_name="retrieval_chunks")
    op.drop_index("ix_retrieval_chunks_content_hash", table_name="retrieval_chunks")
    op.drop_index("ix_retrieval_chunks_evidence_item_id", table_name="retrieval_chunks")
    op.drop_index("ix_retrieval_chunks_internship_id", table_name="retrieval_chunks")
    op.drop_index("ix_retrieval_chunks_resume_id", table_name="retrieval_chunks")
    op.drop_index("ix_retrieval_chunks_user_id", table_name="retrieval_chunks")
    op.drop_table("retrieval_chunks")
