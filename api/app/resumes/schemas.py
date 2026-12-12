"""Pydantic schemas for resumes, editing, the default resume, and evidence items."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

EntryKind = Literal["experience", "project", "education", "certification"]


class ResumeEntry(BaseModel):
    """One card on the resume page: a role, project, degree or certification."""

    kind: EntryKind
    title: str = Field(default="", max_length=300)
    dates: str = Field(default="", max_length=120)
    bullets: list[str] = Field(default_factory=list, max_length=40)


class ParsedResume(BaseModel):
    """Contact-free structured resume sections."""

    summary: str = ""
    education: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    experience: list[str] = Field(default_factory=list)
    projects: list[str] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    # Structured cards. The flat lists above are kept in step for older readers.
    entries: list[ResumeEntry] = Field(default_factory=list)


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
    is_default: bool = False
    parse_method: str
    created_at: datetime
    evidence_items: list[EvidenceItemResponse] = Field(default_factory=list)


class ResumeUpdateRequest(BaseModel):
    """Optional edits to a resume. Nothing has to be reviewed before it is used."""

    label: str = Field(min_length=1, max_length=120)
    parsed: ParsedResume
