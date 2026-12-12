"""Request and response contracts for grounded application drafts."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.retrieval.schemas import RetrievalStrategy


class DraftClaim(BaseModel):
    """A resume excerpt linked to the chunk that supports it."""

    model_config = ConfigDict(extra="forbid")

    requirement: str | None = Field(default=None, max_length=200)
    text: str = Field(min_length=1, max_length=350)
    source_chunk_ids: list[str] = Field(min_length=1, max_length=2)

    @field_validator("source_chunk_ids")
    @classmethod
    def require_unique_sources(cls, value: list[str]) -> list[str]:
        if any(not source_id.strip() for source_id in value):
            raise ValueError("Source chunk IDs must not be blank")
        if len(set(value)) != len(value):
            raise ValueError("Source chunk IDs must be unique")
        return value

    @field_validator("text")
    @classmethod
    def require_non_blank_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Claim text must not be blank")
        return cleaned


class FlaggedClaim(BaseModel):
    text: str = Field(max_length=350)
    reason: str = Field(min_length=1, max_length=240)


class DraftEvidenceSource(BaseModel):
    source_chunk_id: str
    section_label: str
    text: str
    score: float
    requirement: str


class GenerateDraftRequest(BaseModel):
    internship_id: str = Field(min_length=1, max_length=36)
    resume_id: str | None = Field(default=None, min_length=1, max_length=36)
    strategy: RetrievalStrategy | None = None


class AgentAction(BaseModel):
    """One action selected by the hand-written tool-calling loop."""

    # A real model adds keys such as "parameters"; ignore them. Claims stay strict.
    model_config = ConfigDict(extra="ignore")

    action: Literal[
        "get_posting",
        "list_requirements",
        "retrieve_evidence",
        "check_claim",
        "draft",
    ]
    claims: list[DraftClaim] = Field(default_factory=list, max_length=6)
    fit_claims: list[DraftClaim] = Field(default_factory=list, max_length=3)
    resume_emphasis: list[DraftClaim] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def validate_action_output(self) -> "AgentAction":
        if self.action == "check_claim" and not self.claims:
            raise ValueError("check_claim requires at least one claim")
        return self


class AgentDraftResponse(BaseModel):
    draft_id: str
    internship_id: str
    resume_id: str
    fit_claims: list[DraftClaim]
    resume_emphasis: list[DraftClaim]
    evidence: list[DraftEvidenceSource]
    flagged_claims: list[FlaggedClaim]
    covered_requirements: list[str]
    requirement_coverage: float | None
    used_fallback: bool
    fallback_reason: str | None
    cache_hit: bool
    steps: int
    estimated_tokens: int


class AttachDraftRequest(BaseModel):
    tracker_card_id: str = Field(min_length=1, max_length=36)
    reviewed: Literal[True]
    fit_claims: list[DraftClaim] = Field(max_length=3)
    resume_emphasis: list[DraftClaim] = Field(max_length=3)

    @model_validator(mode="after")
    def require_fit_note(self) -> "AttachDraftRequest":
        if not self.fit_claims:
            raise ValueError("At least one reviewed fit claim is required")
        return self
