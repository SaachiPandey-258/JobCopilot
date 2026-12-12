"""Pydantic schemas for resumes, review, role mapping, and evidence items."""

from datetime import datetime

from pydantic import BaseModel, Field


class ParsedResume(BaseModel):
    """Contact-free structured resume sections."""

    summary: str = ""
    education: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    experience: list[str] = Field(default_factory=list)
    projects: list[str] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)


class EvidenceItemResponse(BaseModel):
    """Saved evidence item linked to a reviewed resume."""

    id: str
    kind: str
    title: str
    text: str


class ResumeResponse(BaseModel):
    """Full resume details for review/editing."""

    id: str
    label: str
    parsed: ParsedResume
    status: str
    parse_method: str
    created_at: datetime
    evidence_items: list[EvidenceItemResponse] = Field(default_factory=list)


class ResumeReviewRequest(BaseModel):
    """User-reviewed and corrected resume data before saving evidence_items."""

    label: str = Field(min_length=1, max_length=120)
    parsed: ParsedResume


class RoleMappingEntry(BaseModel):
    """Single role-to-resume assignment."""

    role: str
    resume_id: str


class RoleMappingUpdateRequest(BaseModel):
    """Full role-to-resume mapping update with exactly one default resume."""

    default_resume_id: str
    mappings: list[RoleMappingEntry] = Field(default_factory=list)


class RoleMappingResponse(BaseModel):
    """Current role-to-resume mapping state."""

    default_resume_id: str | None
    mappings: list[RoleMappingEntry]
