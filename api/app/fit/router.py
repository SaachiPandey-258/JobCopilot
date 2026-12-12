"""User-scoped, CSRF-protected, rate-limited "Check my resume" and short-note endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import Session
from app.db.session import get_db
from app.fit.ratelimit import limited
from app.fit.schemas import (
    FitCheckRequest,
    FitCheckResponse,
    FitNoteRequest,
    FitNoteResponse,
    RequirementFeedbackRequest,
)
from app.fit.service import run_check, run_note, set_feedback
from app.llm.client import LLMClient, get_llm_client

router = APIRouter(prefix="/fit", tags=["fit"])
check_limit = limited("check")
note_limit = limited("note")


@router.post("/check", response_model=FitCheckResponse)
async def check_my_resume(
    payload: FitCheckRequest,
    session: Session = Depends(check_limit),
    db: AsyncSession = Depends(get_db),
) -> FitCheckResponse:
    return await run_check(
        db,
        user_id=session.user_id,
        internship_id=payload.internship_id,
        resume_id=payload.resume_id,
    )


@router.post("/feedback", response_model=FitCheckResponse)
async def flag_requirement(
    payload: RequirementFeedbackRequest,
    session: Session = Depends(check_limit),
    db: AsyncSession = Depends(get_db),
) -> FitCheckResponse:
    """Store that a requirement is wrong (or restore it) and return the recomputed check."""
    await set_feedback(
        db,
        user_id=session.user_id,
        internship_id=payload.internship_id,
        requirement_key=payload.requirement_key,
        wrong=payload.wrong,
    )
    return await run_check(
        db,
        user_id=session.user_id,
        internship_id=payload.internship_id,
        resume_id=payload.resume_id,
    )


@router.post("/note", response_model=FitNoteResponse)
async def write_short_note(
    payload: FitNoteRequest,
    session: Session = Depends(note_limit),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> FitNoteResponse:
    return await run_note(
        db,
        user_id=session.user_id,
        person_name=session.user.name,
        internship_id=payload.internship_id,
        resume_id=payload.resume_id,
        llm=llm,
    )
