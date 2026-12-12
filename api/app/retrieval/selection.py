"""User-scoped selection of reviewed resumes for evidence retrieval."""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.resumes.models import Resume, RoleResume

DEFAULT_ROLE_SENTINEL = "__default__"


async def select_reviewed_resume(
    db: AsyncSession,
    *,
    user_id: str,
    resume_id: str | None,
) -> Resume:
    if resume_id:
        resume = (
            await db.execute(
                select(Resume).where(
                    Resume.id == resume_id,
                    Resume.user_id == user_id,
                    Resume.status == "reviewed",
                )
            )
        ).scalar_one_or_none()
        if resume is None:
            raise HTTPException(status_code=404, detail="Reviewed resume not found")
        return resume

    mapping = (
        await db.execute(
            select(RoleResume).where(
                RoleResume.user_id == user_id,
                RoleResume.role == DEFAULT_ROLE_SENTINEL,
                RoleResume.is_default.is_(True),
            )
        )
    ).scalar_one_or_none()
    if mapping is not None:
        resume = (
            await db.execute(
                select(Resume).where(
                    Resume.id == mapping.resume_id,
                    Resume.user_id == user_id,
                    Resume.status == "reviewed",
                )
            )
        ).scalar_one_or_none()
        if resume is not None:
            return resume

    resume = (
        await db.execute(
            select(Resume)
            .where(Resume.user_id == user_id, Resume.status == "reviewed")
            .order_by(Resume.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Review a resume before requesting fit evidence",
        )
    return resume
