"""Schemas for extractive, source-cited resume evidence retrieval."""

from typing import Literal

from pydantic import BaseModel, Field

RetrievalStrategy = Literal["keyword", "dense", "hybrid"]


class EvidenceRequest(BaseModel):
    internship_id: str = Field(min_length=1, max_length=36)
    resume_id: str | None = Field(default=None, min_length=1, max_length=36)
    strategy: RetrievalStrategy | None = None
    limit: int = Field(default=3, ge=1, le=10)


class EvidenceHit(BaseModel):
    source_chunk_id: str
    evidence_item_id: str | None
    source: str
    section_label: str
    text: str
    score: float


class RequirementEvidence(BaseModel):
    requirement: str
    posting_source_chunk_id: str | None
    evidence: list[EvidenceHit]


class EvidenceResponse(BaseModel):
    internship_id: str
    resume_id: str
    strategy: RetrievalStrategy
    requirements: list[RequirementEvidence]
