"""User-scoped, review-only internship drafting endpoints."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.models import AgentDraftCache
from app.agent.schemas import (
    AgentDraftResponse,
    AttachDraftRequest,
    DraftEvidenceSource,
    GenerateDraftRequest,
)
from app.agent.service import generate_agent_draft
from app.agent.verification import filter_grounded_claims
from app.auth.dependencies import require_csrf
from app.auth.models import Session
from app.core.config import settings
from app.db.session import get_db
from app.internships.models import Internship
from app.llm.client import LLMClient, get_llm_client
from app.resumes.models import Resume
from app.retrieval.models import RetrievalChunk
from app.retrieval.schemas import RetrievalStrategy
from app.tracker.models import TrackerCard
from app.tracker.schemas import TrackerCardResponse
from app.tracker.service import card_response

router = APIRouter(prefix="/agent", tags=["drafting"])


@router.post("/drafts/generate", response_model=AgentDraftResponse)
async def generate_draft(
    payload: GenerateDraftRequest,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> AgentDraftResponse:
    strategy: RetrievalStrategy = payload.strategy or settings.retrieval_strategy
    return await generate_agent_draft(
        db,
        user_id=session.user_id,
        person_name=session.user.name,
        internship_id=payload.internship_id,
        resume_id=payload.resume_id,
        strategy=strategy,
        llm=llm,
    )


@router.post(
    "/drafts/{draft_id}/attach",
    response_model=TrackerCardResponse,
)
async def attach_reviewed_draft(
    draft_id: str,
    payload: AttachDraftRequest,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> TrackerCardResponse:
    draft = await db.scalar(
        select(AgentDraftCache).where(
            AgentDraftCache.id == draft_id,
            AgentDraftCache.user_id == session.user_id,
        )
    )
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found")

    card = await db.scalar(
        select(TrackerCard).where(
            TrackerCard.id == payload.tracker_card_id,
            TrackerCard.user_id == session.user_id,
        )
    )
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tracker card not found",
        )
    if card.internship_id != draft.internship_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Draft and tracker card must refer to the same internship",
        )

    resume = await db.scalar(
        select(Resume.id).where(
            Resume.id == draft.resume_id,
            Resume.user_id == session.user_id,
            Resume.status == "reviewed",
        )
    )
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The reviewed resume used for this draft is no longer available",
        )

    source_ids = set(draft.retrieved_chunk_ids)
    persisted_source_ids = set(
        (
            await db.execute(
                select(RetrievalChunk.id).where(
                    RetrievalChunk.id.in_(source_ids),
                    RetrievalChunk.source_type == "resume",
                    RetrievalChunk.user_id == session.user_id,
                    RetrievalChunk.resume_id == draft.resume_id,
                )
            )
        ).scalars().all()
    )
    if persisted_source_ids != source_ids:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Draft evidence is no longer available; generate a new draft",
        )

    raw_evidence = draft.result.get("evidence")
    if not isinstance(raw_evidence, list):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cached draft evidence is invalid; generate a new draft",
        )
    evidence = [
        DraftEvidenceSource.model_validate(item)
        for item in raw_evidence
        if isinstance(item, dict)
    ]
    posting = await db.scalar(
        select(Internship).where(
            Internship.id == draft.internship_id,
            Internship.is_internship.is_(True),
        )
    )
    if posting is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The internship for this draft is no longer available",
        )
    requirements = set(posting.requirements) | set(posting.skills)
    fit_claims, flagged_fit = filter_grounded_claims(
        payload.fit_claims,
        evidence=evidence,
        requirements=requirements,
        require_requirement=True,
    )
    emphasis, flagged_emphasis = filter_grounded_claims(
        payload.resume_emphasis,
        evidence=evidence,
        requirements=requirements,
        require_requirement=False,
    )
    if flagged_fit or flagged_emphasis:
        reason = (flagged_fit or flagged_emphasis)[0].reason
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Review edit is not grounded: {reason}",
        )

    card.fit_note_claims = [claim.model_dump(mode="json") for claim in fit_claims]
    card.resume_emphasis = [claim.model_dump(mode="json") for claim in emphasis]
    card.resume_id = draft.resume_id
    card.draft_reviewed_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(card)
    return card_response(card)
