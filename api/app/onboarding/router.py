"""Onboarding & preferences routes."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_csrf
from app.auth.models import Session, User
from app.db.session import get_db
from app.onboarding.models import UserPreferences
from app.onboarding.schemas import MetadataResponse, PreferencesPayload, PreferencesResponse
from app.onboarding.vocabulary import (
    load_locations,
    load_role_taxonomy,
    load_skills_vocabulary,
    normalize_skills,
    validate_roles,
)

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


@router.get("/metadata", response_model=MetadataResponse)
async def get_metadata() -> MetadataResponse:
    """Return seeded skills vocabulary, role taxonomy, and suggested locations."""
    return MetadataResponse(
        skills=load_skills_vocabulary(),
        roles=load_role_taxonomy(),
        locations=load_locations(),
    )


@router.get("/preferences", response_model=PreferencesResponse)
async def get_preferences(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PreferencesResponse:
    """Return the authenticated user's onboarding/search preferences."""
    prefs = (
        await db.execute(select(UserPreferences).where(UserPreferences.user_id == user.id))
    ).scalar_one_or_none()
    if prefs is None:
        return PreferencesResponse(
            skills=[],
            roles=[],
            locations=[],
            open_to_remote=True,
            open_to_relocate=False,
            min_stipend_inr_month=0,
            include_undisclosed_stipend=True,
            graduation_year=None,
            onboarding_completed=False,
            updated_at=None,
        )
    return PreferencesResponse(
        skills=prefs.skills,
        roles=prefs.roles,
        locations=prefs.locations,
        open_to_remote=prefs.open_to_remote,
        open_to_relocate=prefs.open_to_relocate,
        min_stipend_inr_month=prefs.min_stipend_inr_month,
        include_undisclosed_stipend=prefs.include_undisclosed_stipend,
        graduation_year=prefs.graduation_year,
        onboarding_completed=prefs.onboarding_completed,
        updated_at=prefs.updated_at,
    )


@router.put("/preferences", response_model=PreferencesResponse)
async def upsert_preferences(
    payload: PreferencesPayload,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> PreferencesResponse:
    """Validate, normalize, and save the user's onboarding/search preferences."""
    normalized_skills = normalize_skills(payload.skills)
    if not normalized_skills:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one valid skill is required",
        )
    try:
        validated_roles = validate_roles(payload.roles)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    user_id = session.user_id
    prefs = (
        await db.execute(select(UserPreferences).where(UserPreferences.user_id == user_id))
    ).scalar_one_or_none()
    now = datetime.now(UTC)

    if prefs is None:
        prefs = UserPreferences(
            user_id=user_id,
            skills=normalized_skills,
            roles=validated_roles,
            locations=payload.locations,
            open_to_remote=payload.open_to_remote,
            open_to_relocate=payload.open_to_relocate,
            min_stipend_inr_month=payload.min_stipend_inr_month,
            include_undisclosed_stipend=payload.include_undisclosed_stipend,
            graduation_year=payload.graduation_year,
            onboarding_completed=True,
            updated_at=now,
        )
        db.add(prefs)
    else:
        prefs.skills = normalized_skills
        prefs.roles = validated_roles
        prefs.locations = payload.locations
        prefs.open_to_remote = payload.open_to_remote
        prefs.open_to_relocate = payload.open_to_relocate
        prefs.min_stipend_inr_month = payload.min_stipend_inr_month
        prefs.include_undisclosed_stipend = payload.include_undisclosed_stipend
        prefs.graduation_year = payload.graduation_year
        prefs.onboarding_completed = True
        prefs.updated_at = now

    await db.commit()
    await db.refresh(prefs)
    return PreferencesResponse(
        skills=prefs.skills,
        roles=prefs.roles,
        locations=prefs.locations,
        open_to_remote=prefs.open_to_remote,
        open_to_relocate=prefs.open_to_relocate,
        min_stipend_inr_month=prefs.min_stipend_inr_month,
        include_undisclosed_stipend=prefs.include_undisclosed_stipend,
        graduation_year=prefs.graduation_year,
        onboarding_completed=prefs.onboarding_completed,
        updated_at=prefs.updated_at,
    )
