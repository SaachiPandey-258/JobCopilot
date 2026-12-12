"""Request and response contracts for "Check my resume" and the short note."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Tier = Literal["required", "preferred", "eligibility"]
Status = Literal["covered", "missing"]


class RequirementRow(BaseModel):
    key: str
    label: str
    tier: Tier
    status: Status
    # One short resume line (about 150 characters). Never a skills list, never an ID.
    support: str | None = None


class BreakdownRow(BaseModel):
    label: str
    detail: str


class ResumeOption(BaseModel):
    id: str
    label: str


class FlaggedRequirement(BaseModel):
    key: str
    label: str


class CheckBody(BaseModel):
    """The part of a check that depends only on the posting, the resume and the rubric."""

    # 0 to 5 in half-point steps, or None when the posting lists nothing to measure.
    score: float | None
    summary: str
    breakdown: list[BreakdownRow]
    requirements: list[RequirementRow]
    flagged: list[FlaggedRequirement]
    suggestions: list[str]


class FitCheckResponse(CheckBody):
    internship_id: str
    resume: ResumeOption
    resumes: list[ResumeOption]
    chosen_automatically: bool
    disclaimer: str


class FitCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    internship_id: str = Field(min_length=1, max_length=36)
    resume_id: str | None = Field(default=None, min_length=1, max_length=36)


class RequirementFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    internship_id: str = Field(min_length=1, max_length=36)
    requirement_key: str = Field(min_length=1, max_length=32, pattern=r"^[a-z0-9]+$")
    wrong: bool = True
    resume_id: str | None = Field(default=None, min_length=1, max_length=36)


class FitNoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    internship_id: str = Field(min_length=1, max_length=36)
    resume_id: str | None = Field(default=None, min_length=1, max_length=36)


class FitNoteResponse(BaseModel):
    note: str
    # A plain, user-facing message when AI writing was unavailable. None otherwise.
    message: str | None
    cache_hit: bool
