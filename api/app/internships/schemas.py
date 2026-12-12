"""M4 internship API schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.tracker.statuses import TrackerStatus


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


class InternshipMatchResponse(InternshipResponse):
    matches_preferences: bool = True
    match_score: float
    skill_overlap: float
    embedding_similarity: float
    matched_skills: list[str]
    match_reasons: list[str]
    saved: bool
    hidden: bool
    feedback: Literal["relevant", "not_relevant"] | None
    tracker_status: TrackerStatus | None


class InternshipActionPayload(BaseModel):
    saved: bool | None = None
    hidden: bool | None = None
    feedback: Literal["relevant", "not_relevant"] | None = None

    @model_validator(mode="after")
    def require_an_action(self) -> "InternshipActionPayload":
        if not self.model_fields_set:
            raise ValueError("At least one action field is required")
        if ("saved" in self.model_fields_set and self.saved is None) or (
            "hidden" in self.model_fields_set and self.hidden is None
        ):
            raise ValueError("saved and hidden actions must be boolean")
        return self


class InternshipActionResponse(BaseModel):
    internship_id: str
    saved: bool
    hidden: bool
    feedback: Literal["relevant", "not_relevant"] | None


class IngestRequest(BaseModel):
    provider: str = Field(pattern=r"^(greenhouse|lever)$")
    token: str = Field(min_length=1, max_length=200)


class IngestResponse(BaseModel):
    fetched: int
    inserted: int
    updated: int
