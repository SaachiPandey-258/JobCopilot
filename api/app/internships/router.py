"""Internship ingestion and list routes."""

from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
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
from app.internships.schemas import IngestRequest, IngestResponse, InternshipResponse
from app.llm.client import LLMClient, get_llm_client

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


@router.get("", response_model=list[InternshipResponse])
async def list_internships(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InternshipResponse]:
    rows = (
        await db.execute(
            select(Internship)
            .where(Internship.is_internship.is_(True))
            .order_by(Internship.updated_at.desc())
        )
    ).scalars().all()
    return [
        InternshipResponse(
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
            url=row.url,
            published_at=row.published_at,
            is_internship=row.is_internship,
            duration=row.duration,
            deadline=row.deadline,
        )
        for row in rows
    ]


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
