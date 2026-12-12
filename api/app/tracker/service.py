"""Tracker card creation, status validation, and persistent ordering."""

from datetime import UTC, date, datetime
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.internships.models import Internship
from app.tracker.models import TrackerCard, TrackerStatusHistory
from app.tracker.schemas import TrackerCardResponse
from app.tracker.statuses import TRACKER_TRANSITIONS, TrackerStatus


class InvalidStatusTransitionError(ValueError):
    """Raised when a card is moved along a disallowed workflow edge."""


class InvalidCardPositionError(ValueError):
    """Raised when a card is moved outside its target column bounds."""


def card_response(card: TrackerCard) -> TrackerCardResponse:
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
        fit_note_claims=card.fit_note_claims,
        resume_emphasis=card.resume_emphasis,
        draft_reviewed_at=card.draft_reviewed_at,
        created_at=card.created_at,
        updated_at=card.updated_at,
        allowed_transitions=allowed_transitions(card.status),
    )


def allowed_transitions(status: str) -> list[TrackerStatus]:
    return list(TRACKER_TRANSITIONS[cast(TrackerStatus, status)])


async def _next_position(
    db: AsyncSession,
    user_id: str,
    status: TrackerStatus,
) -> int:
    maximum = await db.scalar(
        select(func.max(TrackerCard.position)).where(
            TrackerCard.user_id == user_id,
            TrackerCard.status == status,
        )
    )
    return (maximum if maximum is not None else -1) + 1


def _record_status_change(
    *,
    db: AsyncSession,
    card: TrackerCard,
    user_id: str,
    previous: str | None,
    current: TrackerStatus,
) -> None:
    db.add(
        TrackerStatusHistory(
            card_id=card.id,
            user_id=user_id,
            from_status=previous,
            to_status=current,
            changed_at=datetime.now(UTC),
        )
    )


async def create_card(
    *,
    db: AsyncSession,
    user_id: str,
    title: str,
    company: str,
    location: str,
    deadline: str | None,
    url: str | None,
    status: TrackerStatus,
    notes: str | None,
    resume_id: str | None,
    applied_at: date | None,
    next_step_at: date | None,
    internship_id: str | None = None,
) -> TrackerCard:
    card = TrackerCard(
        user_id=user_id,
        internship_id=internship_id,
        title=title,
        company=company,
        location=location,
        deadline=deadline,
        url=url,
        status=status,
        position=await _next_position(db, user_id, status),
        notes=notes,
        resume_id=resume_id,
        applied_at=applied_at or (datetime.now(UTC).date() if status == "Applied" else None),
        next_step_at=next_step_at,
    )
    db.add(card)
    await db.flush()
    _record_status_change(db=db, card=card, user_id=user_id, previous=None, current=status)
    return card


async def move_card(
    *,
    db: AsyncSession,
    user_id: str,
    card: TrackerCard,
    target_status: TrackerStatus,
    target_position: int | None,
) -> None:
    current_status = cast(TrackerStatus, card.status)
    if (
        target_status != current_status
        and target_status not in TRACKER_TRANSITIONS[current_status]
    ):
        raise InvalidStatusTransitionError(
            f"Cannot move a card from {current_status} to {target_status}"
        )

    cards = (
        await db.execute(
            select(TrackerCard)
            .where(
                TrackerCard.user_id == user_id,
                TrackerCard.status.in_({current_status, target_status}),
            )
            .order_by(TrackerCard.position, TrackerCard.created_at)
        )
    ).scalars().all()
    current_column = sorted(
        (item for item in cards if item.status == current_status),
        key=lambda item: (item.position, item.created_at),
    )
    target_column = (
        current_column
        if target_status == current_status
        else sorted(
            (item for item in cards if item.status == target_status),
            key=lambda item: (item.position, item.created_at),
        )
    )

    if target_status == current_status:
        target_column.remove(card)
    else:
        current_column.remove(card)
        card.status = target_status
        target_column = list(target_column)
        if target_status == "Applied" and card.applied_at is None:
            card.applied_at = datetime.now(UTC).date()
        _record_status_change(
            db=db,
            card=card,
            user_id=user_id,
            previous=current_status,
            current=target_status,
        )

    insertion_position = len(target_column) if target_position is None else target_position
    if insertion_position > len(target_column):
        raise InvalidCardPositionError("Card position is outside the target column")
    target_column.insert(insertion_position, card)

    for position, item in enumerate(current_column):
        item.position = position
    for position, item in enumerate(target_column):
        item.position = position


async def ensure_internship_card(
    *,
    db: AsyncSession,
    user_id: str,
    internship: Internship,
    status: TrackerStatus,
) -> TrackerCard:
    card = (
        await db.execute(
            select(TrackerCard).where(
                TrackerCard.user_id == user_id,
                TrackerCard.internship_id == internship.id,
            )
        )
    ).scalar_one_or_none()
    if card is None:
        return await create_card(
            db=db,
            user_id=user_id,
            internship_id=internship.id,
            title=internship.title,
            company=internship.company,
            location=internship.location,
            deadline=internship.deadline,
            url=internship.url,
            status=status,
            notes=None,
            resume_id=None,
            applied_at=datetime.now(UTC).date() if status == "Applied" else None,
            next_step_at=None,
        )
    if status == "Applied" and card.status != "Applied":
        await move_card(
            db=db,
            user_id=user_id,
            card=card,
            target_status="Applied",
            target_position=None,
        )
    return card
