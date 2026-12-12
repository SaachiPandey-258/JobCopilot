"""Internship ingestion and list routes."""

import asyncio
from datetime import datetime
from typing import cast

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_csrf
from app.auth.models import Session, User
from app.db.session import get_db
from app.internships.connectors import SSRFError, fetch_greenhouse, fetch_lever
from app.internships.extractor import (
    extract_internship,
    is_internship,
    parse_datetime,
)
from app.internships.models import Internship
from app.internships.schemas import (
    IngestRequest,
    IngestResponse,
    InternshipActionPayload,
    InternshipActionResponse,
    InternshipMatchResponse,
)
from app.llm.client import LLMClient, get_llm_client
from app.matching.models import UserInternshipAction
from app.matching.scoring import MatchScore, score_internships
from app.onboarding.models import UserPreferences
from app.tracker.models import TrackerCard
from app.tracker.service import ensure_internship_card
from app.tracker.statuses import TrackerStatus

router = APIRouter(prefix="/internships", tags=["internships"])


def _greenhouse_posting(raw: dict[str, object], token: str) -> dict[str, object]:
    location = raw.get("location")
    location_name = location.get("name") if isinstance(location, dict) else ""
    return {
        "source_id": str(raw.get("id", "")),
        "company": token,
        "title": str(raw.get("title", "")),
        "location": str(location_name or "Location not disclosed"),
        "description": str(raw.get("content", "")),
        "url": str(raw.get("absolute_url", "")),
        "published_at": parse_datetime(raw.get("updated_at")),
    }


def _lever_posting(raw: dict[str, object], token: str) -> dict[str, object]:
    location = raw.get("categories")
    location_name = ""
    if isinstance(location, dict):
        location_name = str(location.get("location") or "")
    description = raw.get("descriptionPlain") or raw.get("description") or ""
    return {
        "source_id": str(raw.get("id", "")),
        "company": str(raw.get("company") or token),
        "title": str(raw.get("text", "")),
        "location": location_name or "Location not disclosed",
        "description": str(description),
        "url": str(raw.get("hostedUrl") or raw.get("applyUrl") or ""),
        "published_at": parse_datetime(raw.get("createdAt")),
    }


def _posting_datetime(posting: dict[str, object]) -> datetime | None:
    value = posting["published_at"]
    return value if isinstance(value, datetime) else None


@router.get("", response_model=list[InternshipMatchResponse])
async def list_internships(
    saved_only: bool = Query(default=False),
    include_hidden: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InternshipMatchResponse]:
    preferences = (
        await db.execute(select(UserPreferences).where(UserPreferences.user_id == user.id))
    ).scalar_one_or_none()
    if preferences is None or not preferences.onboarding_completed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Complete onboarding before viewing personalized matches",
        )

    rows = (
        await db.execute(
            select(Internship)
            .where(Internship.is_internship.is_(True))
            .order_by(Internship.updated_at.desc())
        )
    ).scalars().all()
    actions = (
        await db.execute(
            select(UserInternshipAction).where(UserInternshipAction.user_id == user.id)
        )
    ).scalars().all()
    actions_by_internship = {action.internship_id: action for action in actions}
    tracker_cards = (
        await db.execute(
            select(TrackerCard).where(
                TrackerCard.user_id == user.id,
                TrackerCard.internship_id.is_not(None),
            )
        )
    ).scalars().all()
    tracker_statuses = {
        card.internship_id: card.status
        for card in tracker_cards
        if card.internship_id is not None
    }
    filtered_rows = []
    for row in rows:
        action = actions_by_internship.get(row.id)
        if not include_hidden and action is not None and action.hidden:
            continue
        if saved_only and (action is None or not action.saved):
            continue
        filtered_rows.append(row)
    matches = await asyncio.to_thread(score_internships, filtered_rows, preferences)
    return [
        _match_response(
            match,
            actions_by_internship.get(match.internship.id),
            tracker_statuses.get(match.internship.id),
        )
        for match in matches
    ]


def _match_response(
    match: MatchScore,
    action: UserInternshipAction | None,
    tracker_status: str | None,
) -> InternshipMatchResponse:
    row = match.internship
    return InternshipMatchResponse(
        id=row.id,
        source=row.source,
        company=row.company,
        title=row.title,
        location=row.location,
        description=row.description,
        skills=row.skills,
        requirements=row.requirements,
        stipend_inr_month=row.stipend_inr_month,
        stipend_disclosed=row.stipend_disclosed,
        remote=row.remote,
        duration=row.duration,
        deadline=row.deadline,
        url=row.url,
        published_at=row.published_at,
        is_internship=row.is_internship,
        matches_preferences=match.matches_preferences,
        match_score=match.score,
        skill_overlap=match.skill_overlap,
        embedding_similarity=match.embedding_similarity,
        matched_skills=match.matched_skills,
        match_reasons=match.reasons,
        saved=action.saved if action else False,
        hidden=action.hidden if action else False,
        feedback=action.feedback if action else None,
        tracker_status=cast(TrackerStatus, tracker_status) if tracker_status else None,
    )


@router.patch("/{internship_id}/actions", response_model=InternshipActionResponse)
async def update_internship_action(
    internship_id: str,
    payload: InternshipActionPayload,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> InternshipActionResponse:
    posting = (
        await db.execute(
            select(Internship).where(
                Internship.id == internship_id,
                Internship.is_internship.is_(True),
            )
        )
    ).scalar_one_or_none()
    if posting is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Internship not found")

    action = (
        await db.execute(
            select(UserInternshipAction).where(
                UserInternshipAction.user_id == session.user_id,
                UserInternshipAction.internship_id == internship_id,
            )
        )
    ).scalar_one_or_none()
    if action is None:
        action = UserInternshipAction(
            user_id=session.user_id,
            internship_id=internship_id,
            saved=False,
            hidden=False,
            feedback=None,
        )
        db.add(action)

    if payload.saved is not None:
        action.saved = payload.saved
    if payload.hidden is not None:
        action.hidden = payload.hidden
    if "feedback" in payload.model_fields_set:
        action.feedback = payload.feedback
    if payload.saved is True:
        await ensure_internship_card(
            db=db,
            user_id=session.user_id,
            internship=posting,
            status="Saved",
        )

    await db.commit()
    return InternshipActionResponse(
        internship_id=internship_id,
        saved=action.saved,
        hidden=action.hidden,
        feedback=action.feedback,
    )


@router.post("/ingest", response_model=IngestResponse)
async def ingest_internships(
    payload: IngestRequest,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> IngestResponse:
    del session
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if payload.provider == "greenhouse":
                raw_postings = await fetch_greenhouse(payload.token, client)
            else:
                raw_postings = await fetch_lever(payload.token, client)
    except (httpx.HTTPError, SSRFError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    inserted = 0
    updated = 0
    for raw in raw_postings:
        posting = (
            _greenhouse_posting(raw, payload.token)
            if payload.provider == "greenhouse"
            else _lever_posting(raw, payload.token)
        )
        source_id = str(posting["source_id"])
        if not source_id:
            continue
        extracted, _method, dedupe_hash = await extract_internship(
            source=payload.provider,
            source_id=source_id,
            company=str(posting["company"]),
            title=str(posting["title"]),
            location=str(posting["location"]),
            description=str(posting["description"]),
            url=str(posting["url"]),
            published_at=_posting_datetime(posting),
            llm=llm,
        )
        internship = (
            await db.execute(
                select(Internship).where(
                    Internship.source == payload.provider,
                    Internship.source_id == source_id,
                )
            )
        ).scalar_one_or_none()
        if internship is None:
            internship = Internship(
                source=payload.provider,
                source_id=source_id,
                dedupe_hash=dedupe_hash,
                is_internship=is_internship(extracted.title, extracted.description),
            )
            db.add(internship)
            inserted += 1
        else:
            updated += 1
        internship.company = extracted.company
        internship.title = extracted.title
        internship.location = extracted.location
        internship.description = extracted.description
        internship.skills = extracted.skills
        internship.requirements = extracted.requirements
        internship.stipend_inr_month = extracted.stipend_inr_month
        internship.stipend_disclosed = extracted.stipend_disclosed
        internship.remote = extracted.remote
        internship.duration = extracted.duration
        internship.deadline = extracted.deadline
        internship.url = str(posting["url"])
        internship.published_at = _posting_datetime(posting)
        internship.is_internship = is_internship(extracted.title, extracted.description)
        internship.dedupe_hash = dedupe_hash
    await db.commit()
    return IngestResponse(fetched=len(raw_postings), inserted=inserted, updated=updated)
