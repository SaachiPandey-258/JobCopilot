"""User-scoped application tracker API."""

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_csrf
from app.auth.models import Session, User
from app.core.config import settings
from app.db.session import get_db
from app.internships.models import Internship
from app.resumes.models import Resume
from app.tracker.models import TrackerCard, TrackerStatusHistory
from app.tracker.schemas import (
    TrackerCardCreate,
    TrackerCardFromInternshipRequest,
    TrackerCardResponse,
    TrackerCardUpdate,
    TrackerConfigResponse,
    TrackerFunnelStep,
    TrackerStatusHistoryResponse,
    TrackerSummaryResponse,
)
from app.tracker.service import (
    InvalidCardPositionError,
    InvalidStatusTransitionError,
    allowed_transitions,
    create_card,
    ensure_internship_card,
    move_card,
)
from app.tracker.statuses import DEFAULT_TRACKER_STATUSES, TrackerStatus

router = APIRouter(prefix="/tracker", tags=["tracker"])


def _card_response(card: TrackerCard) -> TrackerCardResponse:
    return TrackerCardResponse(
        id=card.id,
        internship_id=card.internship_id,
        title=card.title,
        company=card.company,
        location=card.location,
        deadline=card.deadline,
        url=card.url,
        status=cast(TrackerStatus, card.status),
        position=card.position,
        notes=card.notes,
        resume_id=card.resume_id,
        applied_at=card.applied_at,
        next_step_at=card.next_step_at,
        created_at=card.created_at,
        updated_at=card.updated_at,
        allowed_transitions=allowed_transitions(card.status),
    )


async def _validate_resume(
    db: AsyncSession,
    *,
    user_id: str,
    resume_id: str | None,
) -> None:
    if resume_id is None:
        return
    owned_resume = await db.scalar(
        select(Resume.id).where(Resume.id == resume_id, Resume.user_id == user_id)
    )
    if owned_resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")


@router.get("/config", response_model=TrackerConfigResponse)
async def get_tracker_config(
    _user: User = Depends(get_current_user),
) -> TrackerConfigResponse:
    return TrackerConfigResponse(
        statuses=settings.tracker_statuses,
        transitions={
            tracker_status: allowed_transitions(tracker_status)
            for tracker_status in DEFAULT_TRACKER_STATUSES
        },
    )


@router.get("/cards", response_model=list[TrackerCardResponse])
async def list_tracker_cards(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TrackerCardResponse]:
    rows = (
        await db.execute(
            select(TrackerCard).where(TrackerCard.user_id == user.id)
        )
    ).scalars().all()
    status_order = {
        str(value): index for index, value in enumerate(settings.tracker_statuses)
    }
    ordered = sorted(
        rows,
        key=lambda card: (status_order[card.status], card.position, card.created_at),
    )
    return [_card_response(card) for card in ordered]


@router.get("/summary", response_model=TrackerSummaryResponse)
async def get_tracker_summary(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrackerSummaryResponse:
    status_rows = (
        await db.execute(
            select(TrackerCard.status, func.count(TrackerCard.id))
            .where(TrackerCard.user_id == user.id)
            .group_by(TrackerCard.status)
        )
    ).all()
    counts: dict[str, int] = {
        str(tracker_status): 0 for tracker_status in settings.tracker_statuses
    }
    counts.update(
        {str(tracker_status): count for tracker_status, count in status_rows}
    )
    total = sum(counts.values())

    history_rows = (
        await db.execute(
            select(TrackerStatusHistory.card_id, TrackerStatusHistory.to_status)
            .where(TrackerStatusHistory.user_id == user.id)
        )
    ).all()
    reached: dict[str, set[str]] = {}
    for card_id, tracker_status in history_rows:
        reached.setdefault(tracker_status, set()).add(card_id)

    applied_stages = {"Applied", "Online Assessment", "Interview", "Offer", "Rejected"}
    funnel = [
        TrackerFunnelStep(stage="Tracked", count=total),
        TrackerFunnelStep(
            stage="Applied",
            count=len(set().union(*(reached.get(value, set()) for value in applied_stages))),
        ),
        TrackerFunnelStep(
            stage="Online Assessment",
            count=len(reached.get("Online Assessment", set())),
        ),
        TrackerFunnelStep(stage="Interview", count=len(reached.get("Interview", set()))),
        TrackerFunnelStep(stage="Offer", count=len(reached.get("Offer", set()))),
    ]
    return TrackerSummaryResponse(counts=counts, funnel=funnel)


@router.post(
    "/cards",
    response_model=TrackerCardResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_manual_tracker_card(
    payload: TrackerCardCreate,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> TrackerCardResponse:
    await _validate_resume(db, user_id=session.user_id, resume_id=payload.resume_id)
    card = await create_card(
        db=db,
        user_id=session.user_id,
        title=payload.title,
        company=payload.company,
        location=payload.location,
        deadline=payload.deadline,
        url=str(payload.url) if payload.url else None,
        status=payload.status,
        notes=payload.notes,
        resume_id=payload.resume_id,
        applied_at=payload.applied_at,
        next_step_at=payload.next_step_at,
    )
    await db.commit()
    await db.refresh(card)
    return _card_response(card)


@router.post(
    "/from-internship/{internship_id}",
    response_model=TrackerCardResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_tracker_card_from_internship(
    internship_id: str,
    payload: TrackerCardFromInternshipRequest,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> TrackerCardResponse:
    internship = await db.scalar(
        select(Internship).where(
            Internship.id == internship_id,
            Internship.is_internship.is_(True),
        )
    )
    if internship is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Internship not found")
    card = await ensure_internship_card(
        db=db,
        user_id=session.user_id,
        internship=internship,
        status=payload.status,
    )
    await db.commit()
    await db.refresh(card)
    return _card_response(card)


@router.patch("/cards/{card_id}", response_model=TrackerCardResponse)
async def update_tracker_card(
    card_id: str,
    payload: TrackerCardUpdate,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> TrackerCardResponse:
    card = await db.scalar(
        select(TrackerCard).where(
            TrackerCard.id == card_id,
            TrackerCard.user_id == session.user_id,
        )
    )
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tracker card not found")

    if "resume_id" in payload.model_fields_set:
        await _validate_resume(db, user_id=session.user_id, resume_id=payload.resume_id)

    status_changed = payload.status is not None and payload.status != card.status
    position_requested = "position" in payload.model_fields_set
    if status_changed or position_requested:
        target_status = (
            payload.status if payload.status is not None else cast(TrackerStatus, card.status)
        )
        try:
            await move_card(
                db=db,
                user_id=session.user_id,
                card=card,
                target_status=target_status,
                target_position=payload.position,
            )
        except InvalidStatusTransitionError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
        except InvalidCardPositionError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

    for field in ("title", "company", "location", "deadline", "notes", "resume_id"):
        if field in payload.model_fields_set:
            setattr(card, field, getattr(payload, field))
    if "url" in payload.model_fields_set:
        card.url = str(payload.url) if payload.url else None
    if "applied_at" in payload.model_fields_set:
        card.applied_at = payload.applied_at
    if "next_step_at" in payload.model_fields_set:
        card.next_step_at = payload.next_step_at

    await db.commit()
    await db.refresh(card)
    return _card_response(card)


@router.get(
    "/cards/{card_id}/history",
    response_model=list[TrackerStatusHistoryResponse],
)
async def get_tracker_card_history(
    card_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TrackerStatusHistoryResponse]:
    card_exists = await db.scalar(
        select(TrackerCard.id).where(
            TrackerCard.id == card_id,
            TrackerCard.user_id == user.id,
        )
    )
    if card_exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tracker card not found")
    rows = (
        await db.execute(
            select(TrackerStatusHistory)
            .where(
                TrackerStatusHistory.card_id == card_id,
                TrackerStatusHistory.user_id == user.id,
            )
            .order_by(TrackerStatusHistory.changed_at, TrackerStatusHistory.id)
        )
    ).scalars().all()
    return [
        TrackerStatusHistoryResponse(
            id=row.id,
            from_status=cast(TrackerStatus | None, row.from_status),
            to_status=cast(TrackerStatus, row.to_status),
            changed_at=row.changed_at,
        )
        for row in rows
    ]
