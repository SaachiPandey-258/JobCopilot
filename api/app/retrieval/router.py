"""User-scoped, extractive retrieval of resume evidence for an internship."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_csrf
from app.auth.models import Session
from app.core.config import settings
from app.db.session import get_db
from app.internships.models import Internship
from app.retrieval.schemas import (
    EvidenceHit,
    EvidenceRequest,
    EvidenceResponse,
    RequirementEvidence,
    RetrievalStrategy,
)
from app.retrieval.selection import select_reviewed_resume
from app.retrieval.service import (
    ensure_posting_index,
    ensure_resume_index,
    retrieve_resume_evidence,
)

router = APIRouter(prefix="/retrieval", tags=["retrieval"])


@router.post("/evidence", response_model=EvidenceResponse)
async def retrieve_evidence(
    payload: EvidenceRequest,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> EvidenceResponse:
    """Return matching resume snippets with chunk-level citations; no LLM is used."""
    user_id = session.user_id
    posting = (
        await db.execute(
            select(Internship).where(
                Internship.id == payload.internship_id,
                Internship.is_internship.is_(True),
            )
        )
    ).scalar_one_or_none()
    if posting is None:
        raise HTTPException(status_code=404, detail="Internship not found")

    resume = await select_reviewed_resume(
        db, user_id=user_id, resume_id=payload.resume_id
    )
    strategy: RetrievalStrategy = payload.strategy or settings.retrieval_strategy
    posting_chunks = await ensure_posting_index(db, posting)
    await ensure_resume_index(
        db,
        user_id=user_id,
        resume_id=resume.id,
    )
    await db.commit()

    requirement_labels = posting.requirements or posting.skills
    requirement_evidence: list[RequirementEvidence] = []
    for requirement in requirement_labels:
        source_chunk = next(
            (
                chunk
                for chunk in posting_chunks
                if requirement.casefold() in chunk.text.casefold()
            ),
            None,
        )
        ranked = await retrieve_resume_evidence(
            db,
            user_id=user_id,
            resume_id=resume.id,
            query=requirement,
            strategy=strategy,
            limit=payload.limit,
        )
        requirement_evidence.append(
            RequirementEvidence(
                requirement=requirement,
                posting_source_chunk_id=source_chunk.id if source_chunk else None,
                evidence=[
                    EvidenceHit(
                        source_chunk_id=item.chunk.id,
                        evidence_item_id=item.chunk.evidence_item_id,
                        source=resume.label,
                        section_label=item.chunk.section_label,
                        text=item.chunk.text,
                        score=round(item.score, 6),
                    )
                    for item in ranked
                ],
            )
        )

    return EvidenceResponse(
        internship_id=posting.id,
        resume_id=resume.id,
        strategy=strategy,
        requirements=requirement_evidence,
    )
