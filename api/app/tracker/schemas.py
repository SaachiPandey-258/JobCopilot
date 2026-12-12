"""Application tracker API contracts."""

from datetime import date, datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, Field, field_validator, model_validator

from app.tracker.statuses import TrackerStatus

CardStartStatus = Literal["Saved", "Applied"]


class TrackerConfigResponse(BaseModel):
    statuses: list[TrackerStatus]
    transitions: dict[TrackerStatus, list[TrackerStatus]]


class TrackerCardCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    location: str = Field(min_length=1, max_length=200)
    deadline: str | None = Field(default=None, max_length=100)
    url: AnyHttpUrl | None = None
    status: TrackerStatus = "Saved"
    notes: str | None = Field(default=None, max_length=4000)
    resume_id: str | None = Field(default=None, max_length=36)
    applied_at: date | None = None
    next_step_at: date | None = None

    @field_validator("title", "company", "location")
    @classmethod
    def require_non_blank_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field must not be blank")
        return cleaned

    @field_validator("notes")
    @classmethod
    def trim_notes(cls, value: str | None) -> str | None:
        cleaned = value.strip() if value is not None else None
        return cleaned or None

    @field_validator("resume_id")
    @classmethod
    def normalize_resume_id(cls, value: str | None) -> str | None:
        cleaned = value.strip() if value is not None else None
        return cleaned or None

    @field_validator("url")
    @classmethod
    def limit_url_length(cls, value: AnyHttpUrl | None) -> AnyHttpUrl | None:
        if value is not None and len(str(value)) > 1000:
            raise ValueError("URL must not exceed 1000 characters")
        return value


class TrackerCardFromInternshipRequest(BaseModel):
    status: CardStartStatus


class TrackerCardUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    company: str | None = Field(default=None, min_length=1, max_length=200)
    location: str | None = Field(default=None, min_length=1, max_length=200)
    deadline: str | None = Field(default=None, max_length=100)
    url: AnyHttpUrl | None = None
    status: TrackerStatus | None = None
    position: int | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=4000)
    resume_id: str | None = Field(default=None, max_length=36)
    applied_at: date | None = None
    next_step_at: date | None = None

    @model_validator(mode="after")
    def require_update_fields(self) -> "TrackerCardUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one card field is required")
        for field in ("title", "company", "location", "status", "position"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} may not be null")
        return self

    @field_validator("title", "company", "location")
    @classmethod
    def require_non_blank_text(cls, value: str | None) -> str | None:
        cleaned = value.strip() if value is not None else None
        if value is not None and not cleaned:
            raise ValueError("This field must not be blank")
        return cleaned

    @field_validator("notes")
    @classmethod
    def trim_notes(cls, value: str | None) -> str | None:
        cleaned = value.strip() if value is not None else None
        return cleaned or None

    @field_validator("resume_id")
    @classmethod
    def normalize_resume_id(cls, value: str | None) -> str | None:
        cleaned = value.strip() if value is not None else None
        return cleaned or None

    @field_validator("url")
    @classmethod
    def limit_url_length(cls, value: AnyHttpUrl | None) -> AnyHttpUrl | None:
        if value is not None and len(str(value)) > 1000:
            raise ValueError("URL must not exceed 1000 characters")
        return value


class TrackerCardResponse(BaseModel):
    id: str
    internship_id: str | None
    title: str
    company: str
    location: str
    deadline: str | None
    url: str | None
    status: TrackerStatus
    position: int
    notes: str | None
    resume_id: str | None
    applied_at: date | None
    next_step_at: date | None
    fit_note_claims: list[dict[str, object]] | None
    resume_emphasis: list[dict[str, object]] | None
    draft_reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    allowed_transitions: list[TrackerStatus]


class TrackerFunnelStep(BaseModel):
    stage: str
    count: int


class TrackerSummaryResponse(BaseModel):
    counts: dict[str, int]
    funnel: list[TrackerFunnelStep]


class TrackerStatusHistoryResponse(BaseModel):
    id: str
    from_status: TrackerStatus | None
    to_status: TrackerStatus
    changed_at: datetime
