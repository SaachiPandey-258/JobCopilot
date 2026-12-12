"""Resumes are used as soon as they are parsed: cards, one-bullet evidence, one default.

Revision ID: 0012
Revises: 0011

Backward compatible: the flat parsed lists are kept; cards are added next to them.
Role-to-resume rows are collapsed to a single default per user.
"""

import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_ROLE = "__default__"


def upgrade() -> None:
    from app.resumes.router import build_evidence_items
    from app.resumes.schemas import ParsedResume
    from app.resumes.structure import ensure_entries

    bind = op.get_bind()
    resumes = bind.execute(
        sa.text("SELECT id, user_id, parsed FROM resumes ORDER BY created_at DESC")
    ).fetchall()
    evidence = sa.table(
        "evidence_items",
        sa.column("id"),
        sa.column("user_id"),
        sa.column("resume_id"),
        sa.column("kind"),
        sa.column("title"),
        sa.column("text"),
    )
    newest_by_user: dict[str, str] = {}
    for resume_id, user_id, parsed_raw in resumes:
        newest_by_user.setdefault(str(user_id), str(resume_id))
        data = json.loads(parsed_raw) if isinstance(parsed_raw, str) else parsed_raw
        parsed = ensure_entries(ParsedResume.model_validate(data or {}))
        bind.execute(
            sa.text(
                "UPDATE resumes SET parsed = CAST(:parsed AS JSON), status = 'ready' "
                "WHERE id = :id"
            ),
            {"parsed": json.dumps(parsed.model_dump()), "id": resume_id},
        )
        bind.execute(
            sa.text("DELETE FROM evidence_items WHERE resume_id = :id"), {"id": resume_id}
        )
        rows = [
            {
                "id": str(uuid.uuid4()),
                "user_id": user_id,
                "resume_id": resume_id,
                "kind": item.kind,
                "title": item.title,
                "text": item.text,
            }
            for item in build_evidence_items(
                user_id=str(user_id), resume_id=str(resume_id), parsed=parsed
            )
        ]
        if rows:
            op.bulk_insert(evidence, rows)

    # One default per user: keep the existing default if there is one, else the newest.
    existing = {
        str(user_id): str(resume_id)
        for user_id, resume_id in bind.execute(
            sa.text(
                "SELECT user_id, resume_id FROM role_resumes "
                "WHERE role = :r AND is_default = true"
            ),
            {"r": DEFAULT_ROLE},
        )
    }
    bind.execute(sa.text("DELETE FROM role_resumes"))
    for user_id, newest in newest_by_user.items():
        bind.execute(
            sa.text(
                "INSERT INTO role_resumes (user_id, role, resume_id, is_default) "
                "VALUES (:u, :r, :res, true)"
            ),
            {"u": user_id, "r": DEFAULT_ROLE, "res": existing.get(user_id, newest)},
        )


def downgrade() -> None:
    # Cards stay in the JSON (older code ignores them); only the status label is restored.
    op.execute("UPDATE resumes SET status = 'reviewed'")
