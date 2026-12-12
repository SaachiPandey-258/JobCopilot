"""Resume upload, parsing, review, evidence generation, and role-mapping routes."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.dependencies import get_current_user, require_csrf
from app.auth.models import Session, User
from app.db.session import get_db
from app.llm.client import LLMClient, get_llm_client
from app.onboarding.vocabulary import normalize_skills, validate_roles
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
    ResumeReviewRequest,
    RoleMappingEntry,
    RoleMappingResponse,
    RoleMappingUpdateRequest,
)

router = APIRouter(prefix="/resumes", tags=["resumes"])

DEFAULT_ROLE_SENTINEL = "__default__"


def _to_resume_response(resume: Resume, items: list[EvidenceItem] | None = None) -> ResumeResponse:
    ev_list = items if items is not None else resume.evidence_items
    return ResumeResponse(
        id=resume.id,
        label=resume.label,
        parsed=ParsedResume.model_validate(resume.parsed),
        status=resume.status,
        parse_method=resume.parse_method,
        created_at=resume.created_at,
        evidence_items=[
            EvidenceItemResponse(
                id=ev.id,
                kind=ev.kind,
                title=ev.title,
                text=ev.text,
            )
            for ev in ev_list
        ],
    )


def _build_evidence_items(
    *, user_id: str, resume_id: str, parsed: ParsedResume
) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    for idx, proj in enumerate(parsed.projects, start=1):
        items.append(
            EvidenceItem(
                user_id=user_id,
                resume_id=resume_id,
                kind="project",
                title=f"Project {idx}",
                text=proj,
            )
        )
    for idx, exp in enumerate(parsed.experience, start=1):
        items.append(
            EvidenceItem(
                user_id=user_id,
                resume_id=resume_id,
                kind="experience",
                title=f"Experience {idx}",
                text=exp,
            )
        )
    for idx, edu in enumerate(parsed.education, start=1):
        items.append(
            EvidenceItem(
                user_id=user_id,
                resume_id=resume_id,
                kind="education",
                title=f"Education {idx}",
                text=edu,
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
    return [_to_resume_response(r) for r in rows]


@router.get("/role-mapping", response_model=RoleMappingResponse)
async def get_role_mapping(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RoleMappingResponse:
    """Get the user's role-to-resume mappings and default resume."""
    rows = (
        await db.execute(select(RoleResume).where(RoleResume.user_id == user.id))
    ).scalars().all()
    default_id: str | None = None
    mappings: list[RoleMappingEntry] = []
    for row in rows:
        if row.is_default or row.role == DEFAULT_ROLE_SENTINEL:
            default_id = row.resume_id
        else:
            mappings.append(RoleMappingEntry(role=row.role, resume_id=row.resume_id))
    return RoleMappingResponse(default_resume_id=default_id, mappings=mappings)


@router.put("/role-mapping", response_model=RoleMappingResponse)
async def update_role_mapping(
    payload: RoleMappingUpdateRequest,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> RoleMappingResponse:
    """Assign resumes to target roles and set exactly one default resume."""
    user_id = session.user_id
    user_resume_ids = set(
        (await db.execute(select(Resume.id).where(Resume.user_id == user_id))).scalars().all()
    )
    if payload.default_resume_id not in user_resume_ids:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Default resume not found",
        )

    validated_entries: list[RoleMappingEntry] = []
    for entry in payload.mappings:
        if entry.resume_id not in user_resume_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Resume not found for role {entry.role}",
            )
        try:
            canonical = validate_roles([entry.role])[0]
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
        validated_entries.append(RoleMappingEntry(role=canonical, resume_id=entry.resume_id))

    await db.execute(delete(RoleResume).where(RoleResume.user_id == user_id))
    db.add(
        RoleResume(
            user_id=user_id,
            role=DEFAULT_ROLE_SENTINEL,
            resume_id=payload.default_resume_id,
            is_default=True,
        )
    )
    seen_roles: set[str] = set()
    final_entries: list[RoleMappingEntry] = []
    for entry in validated_entries:
        if entry.role in seen_roles:
            continue
        seen_roles.add(entry.role)
        final_entries.append(entry)
        db.add(
            RoleResume(
                user_id=user_id,
                role=entry.role,
                resume_id=entry.resume_id,
                is_default=False,
            )
        )

    await db.commit()
    return RoleMappingResponse(
        default_resume_id=payload.default_resume_id,
        mappings=final_entries,
    )


@router.post("/upload", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    label: str = Form(default=""),
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> ResumeResponse:
    """Upload PDF/DOCX in memory, extract & parse text, discard binary, await user review."""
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
        status="pending_review",
        parse_method=parse_method,
    )
    db.add(resume)
    await db.commit()
    await db.refresh(resume)
    return _to_resume_response(resume, items=[])


@router.get("/{resume_id}", response_model=ResumeResponse)
async def get_resume(
    resume_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Fetch a single resume and its evidence items."""
    stmt = (
        select(Resume)
        .options(selectinload(Resume.evidence_items))
        .where(Resume.id == resume_id, Resume.user_id == user.id)
    )
    resume = (await db.execute(stmt)).scalar_one_or_none()
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    return _to_resume_response(resume)


@router.put("/{resume_id}/review", response_model=ResumeResponse)
async def review_resume(
    resume_id: str,
    payload: ResumeReviewRequest,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Save user-reviewed resume structure and generate grounded evidence_items."""
    stmt = select(Resume).where(Resume.id == resume_id, Resume.user_id == session.user_id)
    resume = (await db.execute(stmt)).scalar_one_or_none()
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")

    cleaned_parsed = payload.parsed.model_copy(
        update={"skills": normalize_skills(payload.parsed.skills)}
    )
    resume.label = payload.label.strip()
    resume.parsed = cleaned_parsed.model_dump()
    resume.status = "reviewed"

    await db.execute(delete(EvidenceItem).where(EvidenceItem.resume_id == resume.id))
    new_items = _build_evidence_items(
        user_id=session.user_id,
        resume_id=resume.id,
        parsed=cleaned_parsed,
    )
    for item in new_items:
        db.add(item)

    await db.commit()
    await db.refresh(resume)
    return _to_resume_response(resume, items=new_items)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    resume_id: str,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a resume and its evidence items."""
    stmt = select(Resume).where(Resume.id == resume_id, Resume.user_id == session.user_id)
    resume = (await db.execute(stmt)).scalar_one_or_none()
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    await db.delete(resume)
    await db.commit()
