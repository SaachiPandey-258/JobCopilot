"""Orchestration for "Check my resume" and the short note: ownership, caching, selection."""

import hashlib
import json
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.schemas import DraftClaim, DraftEvidenceSource
from app.agent.service import PROMPT_VERSION, run_tool_loop
from app.agent.verification import deterministic_fallback, filter_grounded_claims
from app.core.config import settings
from app.fit.check import (
    DISCLAIMER,
    CheckResult,
    PostingInput,
    PreferencesInput,
    ResumeInput,
    candidate_keys,
    check_resume,
)
from app.fit.models import FitCache, RequirementFeedback
from app.fit.rubric import RUBRIC_VERSION, weights
from app.fit.schemas import (
    CheckBody,
    FitCheckResponse,
    FitNoteResponse,
    FlaggedRequirement,
    ResumeOption,
)
from app.internships.models import Internship
from app.llm.client import LLMClient, RulesOnlyLLMClient
from app.llm.redact import redact_pii
from app.onboarding.models import UserPreferences
from app.resumes.models import Resume, RoleResume

DEFAULT_ROLE_SENTINEL = "__default__"
MAX_NOTE_CLAIMS = 3
NOTE_VERSION = "fit-note-v1"
NO_RESUME_DETAIL = "Upload a resume to check how well it fits."
AI_UNAVAILABLE = (
    "AI writing is not available right now, so this note was put together from lines "
    "in your resume."
)
NOTHING_TO_SAY = (
    "We could not find lines in your resume that match this posting, so there is "
    "nothing to base a note on yet."
)


def _digest(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()
    return hashlib.sha256(raw).hexdigest()


def posting_input(posting: Internship) -> PostingInput:
    return PostingInput(
        title=posting.title,
        company=posting.company,
        location=posting.location,
        description=posting.description,
        skills=list(posting.skills),
        requirements=list(posting.requirements),
        remote=posting.remote,
    )


def resume_input(resume: Resume) -> ResumeInput:
    parsed = resume.parsed if isinstance(resume.parsed, dict) else {}
    return ResumeInput(parsed=parsed, raw_text=resume.raw_text)


async def load_posting(db: AsyncSession, internship_id: str) -> Internship:
    posting = await db.scalar(
        select(Internship).where(Internship.id == internship_id, Internship.is_internship.is_(True))
    )
    if posting is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Internship not found")
    return posting


async def load_resumes(db: AsyncSession, user_id: str) -> list[Resume]:
    rows = await db.scalars(
        select(Resume).where(Resume.user_id == user_id).order_by(Resume.created_at.desc())
    )
    resumes = list(rows)
    if not resumes:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=NO_RESUME_DETAIL)
    return resumes


async def load_preferences(db: AsyncSession, user_id: str) -> PreferencesInput | None:
    prefs = await db.scalar(select(UserPreferences).where(UserPreferences.user_id == user_id))
    if prefs is None:
        return None
    return PreferencesInput(
        locations=list(prefs.locations),
        open_to_remote=prefs.open_to_remote,
        open_to_relocate=prefs.open_to_relocate,
        graduation_year=prefs.graduation_year,
    )


async def load_flagged(db: AsyncSession, user_id: str, internship_id: str) -> frozenset[str]:
    rows = await db.scalars(
        select(RequirementFeedback.requirement_key).where(
            RequirementFeedback.user_id == user_id,
            RequirementFeedback.internship_id == internship_id,
        )
    )
    return frozenset(rows)


async def default_resume_id(db: AsyncSession, user_id: str) -> str | None:
    return await db.scalar(
        select(RoleResume.resume_id).where(
            RoleResume.user_id == user_id,
            RoleResume.role == DEFAULT_ROLE_SENTINEL,
            RoleResume.is_default.is_(True),
        )
    )


def _check_hash(
    posting: PostingInput,
    resume: Resume,
    prefs: PreferencesInput | None,
    flagged: frozenset[str],
) -> str:
    return _digest(
        {
            "rubric": RUBRIC_VERSION,
            "weights": weights(),
            "posting": [
                posting.title,
                posting.location,
                posting.remote,
                posting.description,
                posting.skills,
                posting.requirements,
            ],
            "resume": [resume.parsed, resume.raw_text],
            "prefs": None
            if prefs is None
            else [
                prefs.locations,
                prefs.open_to_remote,
                prefs.open_to_relocate,
                prefs.graduation_year,
            ],
            "flagged": sorted(flagged),
        }
    )


async def _cache_get(
    db: AsyncSession, *, user_id: str, kind: str, content_hash: str
) -> dict[str, object] | None:
    row = await db.scalar(
        select(FitCache).where(
            FitCache.user_id == user_id,
            FitCache.kind == kind,
            FitCache.content_hash == content_hash,
        )
    )
    return row.result if row is not None else None


async def _cache_put(
    db: AsyncSession,
    *,
    user_id: str,
    internship_id: str,
    resume_id: str,
    kind: str,
    content_hash: str,
    result: dict[str, object],
) -> None:
    insert = postgres_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    table = FitCache.__table__
    await db.execute(
        insert(FitCache)
        .values(
            id=_digest([user_id, kind, content_hash])[:36],
            user_id=user_id,
            internship_id=internship_id,
            resume_id=resume_id,
            kind=kind,
            content_hash=content_hash,
            result=result,
            created_at=datetime.now(UTC),
        )
        .on_conflict_do_nothing(
            index_elements=[table.c.user_id, table.c.kind, table.c.content_hash]
        )
    )
    await db.commit()


def _body(result: CheckResult) -> CheckBody:
    return CheckBody(
        score=result.score,
        summary=result.summary,
        breakdown=result.breakdown,
        requirements=result.requirements,
        flagged=[FlaggedRequirement(key=key, label=label) for key, label in result.flagged],
        suggestions=result.suggestions,
    )


async def check_one(
    db: AsyncSession,
    *,
    user_id: str,
    posting: Internship,
    resume: Resume,
    prefs: PreferencesInput | None,
    flagged: frozenset[str],
) -> tuple[CheckBody, bool]:
    """Return the check for one resume and whether it came from the cache."""
    content_hash = _check_hash(posting_input(posting), resume, prefs, flagged)
    cached = await _cache_get(db, user_id=user_id, kind="check", content_hash=content_hash)
    if cached is not None:
        return CheckBody.model_validate(cached), True
    body = _body(check_resume(posting_input(posting), resume_input(resume), prefs, flagged))
    await _cache_put(
        db,
        user_id=user_id,
        internship_id=posting.id,
        resume_id=resume.id,
        kind="check",
        content_hash=content_hash,
        result=body.model_dump(mode="json"),
    )
    return body, False


async def run_check(
    db: AsyncSession, *, user_id: str, internship_id: str, resume_id: str | None
) -> FitCheckResponse:
    posting = await load_posting(db, internship_id)
    resumes = await load_resumes(db, user_id)
    prefs = await load_preferences(db, user_id)
    flagged = await load_flagged(db, user_id, internship_id)
    default_id = await default_resume_id(db, user_id)

    if resume_id is not None:
        chosen = next((r for r in resumes if r.id == resume_id), None)
        if chosen is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
        body, _ = await check_one(
            db, user_id=user_id, posting=posting, resume=chosen, prefs=prefs, flagged=flagged
        )
    else:
        best: tuple[tuple[float, bool, datetime], Resume, CheckBody] | None = None
        for resume in resumes:
            candidate, _ = await check_one(
                db, user_id=user_id, posting=posting, resume=resume, prefs=prefs, flagged=flagged
            )
            rank = (
                candidate.score if candidate.score is not None else -1.0,
                resume.id == default_id,
                resume.created_at,
            )
            if best is None or rank > best[0]:
                best = (rank, resume, candidate)
        assert best is not None
        _, chosen, body = best

    return FitCheckResponse(
        **body.model_dump(),
        internship_id=posting.id,
        resume=ResumeOption(id=chosen.id, label=chosen.label),
        resumes=[ResumeOption(id=r.id, label=r.label) for r in resumes],
        chosen_automatically=resume_id is None,
        disclaimer=DISCLAIMER,
    )


async def set_feedback(
    db: AsyncSession,
    *,
    user_id: str,
    internship_id: str,
    requirement_key: str,
    wrong: bool,
) -> None:
    posting = await load_posting(db, internship_id)
    prefs = await load_preferences(db, user_id)
    known = candidate_keys(posting_input(posting), prefs)
    if requirement_key not in known:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found")
    await db.execute(
        delete(RequirementFeedback).where(
            RequirementFeedback.user_id == user_id,
            RequirementFeedback.internship_id == internship_id,
            RequirementFeedback.requirement_key == requirement_key,
        )
    )
    if wrong:
        db.add(
            RequirementFeedback(
                user_id=user_id,
                internship_id=internship_id,
                requirement_key=requirement_key,
                label=known[requirement_key][:300],
            )
        )
    await db.commit()


def _first_name_signature(name: str) -> str:
    return " ".join(name.split())[:80]


def compose_note(*, title: str, company: str, claims: list[DraftClaim], person_name: str) -> str:
    bullets = "\n".join(f"- {claim.text.replace('[NAME]', person_name)}" for claim in claims)
    signature = _first_name_signature(person_name)
    return (
        "Hello,\n\n"
        f"I am applying for the {title} role at {company}. "
        "A few things from my background that fit the role:\n\n"
        f"{bullets}\n\n"
        "I would be glad to share more. Thank you for your time.\n\n"
        f"{signature}"
    ).rstrip()


async def run_note(
    db: AsyncSession,
    *,
    user_id: str,
    person_name: str,
    internship_id: str,
    resume_id: str | None,
    llm: LLMClient,
) -> FitNoteResponse:
    posting = await load_posting(db, internship_id)
    resumes = await load_resumes(db, user_id)
    prefs = await load_preferences(db, user_id)
    flagged = await load_flagged(db, user_id, internship_id)

    if resume_id is not None:
        chosen = next((r for r in resumes if r.id == resume_id), None)
        if chosen is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    else:
        checked = await run_check(db, user_id=user_id, internship_id=internship_id, resume_id=None)
        chosen = next(r for r in resumes if r.id == checked.resume.id)

    result = check_resume(posting_input(posting), resume_input(chosen), prefs, flagged)
    redact = llm.is_external
    evidence: list[DraftEvidenceSource] = []
    seen_lines: set[str] = set()
    for label, line in result.support_lines:
        if line.id in seen_lines:
            continue
        seen_lines.add(line.id)
        text = redact_pii(line.text, person_name=person_name) if redact else line.text
        evidence.append(
            DraftEvidenceSource(
                source_chunk_id=line.id,
                section_label=line.section.title(),
                text=text[:350],
                score=round(1.0 - 0.01 * len(evidence), 4),
                requirement=label,
            )
        )
    requirements = [item.requirement for item in evidence]

    if not evidence:
        return FitNoteResponse(note="", message=NOTHING_TO_SAY, cache_hit=False)

    content_hash = _digest(
        {
            "version": NOTE_VERSION,
            "prompt": PROMPT_VERSION,
            "provider": settings.llm_provider,
            "model": settings.llm_model,
            "gemini_fallback_model": settings.gemini_fallback_model,
            "groq_model": settings.groq_model,
            "posting": [posting.id, posting.title, posting.company, posting.description],
            "resume": chosen.id,
            "evidence": [item.model_dump(mode="json") for item in evidence],
            "person": person_name,
        }
    )
    cached = await _cache_get(db, user_id=user_id, kind="note", content_hash=content_hash)
    if cached is not None:
        return FitNoteResponse.model_validate({**cached, "cache_hit": True})

    final_action, _steps, _tokens, _reason = await run_tool_loop(
        db,
        user_id=user_id,
        posting=posting,
        requirements=requirements,
        evidence=evidence,
        llm=llm,
    )
    requirement_set = set(requirements)
    grounded, _flagged_claims = filter_grounded_claims(
        final_action.fit_claims if final_action else [],
        evidence=evidence,
        requirements=requirement_set,
        require_requirement=True,
    )
    used_fallback = final_action is None or not grounded
    if used_fallback:
        grounded, _ = deterministic_fallback(evidence, limit=MAX_NOTE_CLAIMS)
    grounded = grounded[:MAX_NOTE_CLAIMS]

    response = FitNoteResponse(
        note=compose_note(
            title=posting.title,
            company=posting.company,
            claims=grounded,
            person_name=person_name,
        ),
        message=(
            AI_UNAVAILABLE if used_fallback and not isinstance(llm, RulesOnlyLLMClient) else None
        ),
        cache_hit=False,
    )
    cacheable = isinstance(llm, RulesOnlyLLMClient) or not used_fallback
    if cacheable:
        await _cache_put(
            db,
            user_id=user_id,
            internship_id=posting.id,
            resume_id=chosen.id,
            kind="note",
            content_hash=content_hash,
            result=response.model_dump(mode="json"),
        )
    return response
