"""M4 internship API schemas."""

from datetime import datetime

from pydantic import BaseModel, Field


class InternshipResponse(BaseModel):
    id: str
    source: str
    company: str
    title: str
    location: str
    description: str
    skills: list[str]
    requirements: list[str]
    stipend_inr_month: int | None
    stipend_disclosed: bool
    remote: bool
    duration: str | None
    deadline: str | None
    url: str
    published_at: datetime | None
    is_internship: bool


class IngestRequest(BaseModel):
    provider: str = Field(pattern=r"^(greenhouse|lever)$")
    token: str = Field(min_length=1, max_length=200)


class IngestResponse(BaseModel):
    fetched: int
    inserted: int
    updated: int
