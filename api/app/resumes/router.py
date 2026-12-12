"""Resume upload, instant parsing, editing, default resume and evidence routes."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.dependencies import get_current_user, require_csrf
from app.auth.models import Session, User
from app.db.session import get_db
from app.fit.ratelimit import limited
from app.llm.client import LLMClient, get_llm_client
from app.onboarding.vocabulary import normalize_skills
from app.resumes.extractor import (
    ResumeExtractionError,
    ScannedPDFError,
    extract_resume_text,
)
from app.resumes.models import EvidenceItem, Resume, RoleResume
from app.resumes.parser import parse_resume
from app.resumes.schemas import (
    EvidenceItemResponse,
    ParsedResume,
    ResumeResponse,
    ResumeUpdateRequest,
)
from app.resumes.structure import ensure_entries, sync_flat_lists

router = APIRouter(prefix="/resumes", tags=["resumes"])
upload_limit = limited("upload")

# The "default resume" is stored as one marker row; there is no per-role mapping any more.
DEFAULT_ROLE_SENTINEL = "__default__"
READY = "ready"


def _to_resume_response(
    resume: Resume,
    items: list[EvidenceItem] | None = None,
    *,
    default_id: str | None = None,
) -> ResumeResponse:
    ev_list = items if items is not None else resume.evidence_items
    return ResumeResponse(
        id=resume.id,
        label=resume.label,
        parsed=ensure_entries(ParsedResume.model_validate(resume.parsed)),
        status=resume.status,
        is_default=default_id == resume.id,
        parse_method=resume.parse_method,
        created_at=resume.created_at,
        evidence_items=[
            EvidenceItemResponse(id=ev.id, kind=ev.kind, title=ev.title, text=ev.text)
            for ev in ev_list
        ],
    )


def build_evidence_items(
    *, user_id: str, resume_id: str, parsed: ParsedResume
) -> list[EvidenceItem]:
    """One resume bullet becomes one evidence item (one chunk), never a whole section."""
    items: list[EvidenceItem] = []
    for entry in ensure_entries(parsed).entries:
        title = (entry.title or entry.kind.title())[:200]
        texts = [bullet.strip() for bullet in entry.bullets if bullet.strip()]
        if not texts:
            heading = f"{entry.title} ({entry.dates})" if entry.dates else entry.title
            texts = [heading.strip()] if heading.strip() else []
        for text in texts:
            items.append(
                EvidenceItem(
                    user_id=user_id,
                    resume_id=resume_id,
                    kind=entry.kind,
                    title=title,
                    text=text,
                )
            )
    if parsed.skills:
        items.append(
            EvidenceItem(
                user_id=user_id,
                resume_id=resume_id,
                kind="skill",
                title="Technical & Domain Skills",
                text=", ".join(parsed.skills),
            )
        )
    return items


async def _default_resume_id(db: AsyncSession, user_id: str) -> str | None:
    return await db.scalar(
        select(RoleResume.resume_id).where(
            RoleResume.user_id == user_id,
            RoleResume.role == DEFAULT_ROLE_SENTINEL,
            RoleResume.is_default.is_(True),
        )
    )


async def _set_default(db: AsyncSession, user_id: str, resume_id: str) -> None:
    await db.execute(delete(RoleResume).where(RoleResume.user_id == user_id))
    db.add(
        RoleResume(
            user_id=user_id, role=DEFAULT_ROLE_SENTINEL, resume_id=resume_id, is_default=True
        )
    )


async def _owned_resume(db: AsyncSession, resume_id: str, user_id: str) -> Resume:
    resume = (
        await db.execute(
            select(Resume)
            .options(selectinload(Resume.evidence_items))
            .where(Resume.id == resume_id, Resume.user_id == user_id)
        )
    ).scalar_one_or_none()
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    return resume


@router.get("", response_model=list[ResumeResponse])
async def list_resumes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ResumeResponse]:
    """List all resumes for the current user."""
    stmt = (
        select(Resume)
        .options(selectinload(Resume.evidence_items))
        .where(Resume.user_id == user.id)
        .order_by(Resume.created_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    default_id = await _default_resume_id(db, user.id)
    return [_to_resume_response(r, default_id=default_id) for r in rows]


@router.post("/upload", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    label: str = Form(default=""),
    session: Session = Depends(upload_limit),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> ResumeResponse:
    """Upload PDF/DOCX in memory, parse it straight away and use it. No review step."""
    raw_bytes = await file.read()
    filename = file.filename or "resume"
    try:
        raw_text = await extract_resume_text(filename, raw_bytes)
    except ScannedPDFError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except ResumeExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    finally:
        await file.close()

    parsed, parse_method = await parse_resume(
        raw_text,
        llm=llm,
        user_id=session.user_id,
        person_name=session.user.name,
    )
    clean_label = (label.strip() or filename.rsplit(".", 1)[0] or "My Resume")[:120]

    resume = Resume(
        user_id=session.user_id,
        label=clean_label,
        raw_text=raw_text,
        parsed=parsed.model_dump(),
        status=READY,
        parse_method=parse_method,
    )
    db.add(resume)
    await db.flush()
    items = build_evidence_items(user_id=session.user_id, resume_id=resume.id, parsed=parsed)
    for item in items:
        db.add(item)
    default_id = await _default_resume_id(db, session.user_id)
    if default_id is None:
        await _set_default(db, session.user_id, resume.id)
        default_id = resume.id
    await db.commit()
    await db.refresh(resume)
    return _to_resume_response(resume, items=items, default_id=default_id)


@router.get("/{resume_id}", response_model=ResumeResponse)
async def get_resume(
    resume_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Fetch a single resume and its evidence items."""
    resume = await _owned_resume(db, resume_id, user.id)
    return _to_resume_response(resume, default_id=await _default_resume_id(db, user.id))


async def _save_edits(
    resume_id: str,
    payload: ResumeUpdateRequest,
    session: Session,
    db: AsyncSession,
) -> ResumeResponse:
    resume = await _owned_resume(db, resume_id, session.user_id)
    parsed = payload.parsed
    if parsed.entries:
        parsed = sync_flat_lists(parsed)
    cleaned = ensure_entries(parsed.model_copy(update={"skills": normalize_skills(parsed.skills)}))
    resume.label = payload.label.strip()
    resume.parsed = cleaned.model_dump()
    resume.status = READY
    await db.execute(delete(EvidenceItem).where(EvidenceItem.resume_id == resume.id))
    items = build_evidence_items(user_id=session.user_id, resume_id=resume.id, parsed=cleaned)
    for item in items:
        db.add(item)
    await db.commit()
    await db.refresh(resume)
    return _to_resume_response(
        resume, items=items, default_id=await _default_resume_id(db, session.user_id)
    )


@router.put("/{resume_id}", response_model=ResumeResponse)
async def update_resume(
    resume_id: str,
    payload: ResumeUpdateRequest,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Optional edits to the label, skills or cards. Evidence is rebuilt from the cards."""
    return await _save_edits(resume_id, payload, session, db)


@router.put("/{resume_id}/review", response_model=ResumeResponse, include_in_schema=False)
async def update_resume_legacy(
    resume_id: str,
    payload: ResumeUpdateRequest,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Old path kept so earlier clients keep working; it behaves exactly like PUT /{id}."""
    return await _save_edits(resume_id, payload, session, db)


@router.put("/{resume_id}/default", response_model=ResumeResponse)
async def make_default(
    resume_id: str,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Choose which resume is used when none is picked."""
    resume = await _owned_resume(db, resume_id, session.user_id)
    await _set_default(db, session.user_id, resume.id)
    await db.commit()
    return _to_resume_response(resume, default_id=resume.id)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    resume_id: str,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a resume and its evidence. The newest remaining resume becomes the default."""
    resume = await _owned_resume(db, resume_id, session.user_id)
    was_default = await _default_resume_id(db, session.user_id) == resume.id
    await db.delete(resume)
    await db.flush()
    if was_default:
        await db.execute(delete(RoleResume).where(RoleResume.user_id == session.user_id))
        newest = await db.scalar(
            select(Resume.id)
            .where(Resume.user_id == session.user_id)
            .order_by(Resume.created_at.desc())
            .limit(1)
        )
        if newest is not None:
            await _set_default(db, session.user_id, newest)
    await db.commit()
