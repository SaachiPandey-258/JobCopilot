"""Pydantic schemas for onboarding metadata and user preferences."""

from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.onboarding.vocabulary import SkillEntry


class MetadataResponse(BaseModel):
    """Controlled skills vocabulary, role taxonomy, and suggested locations."""

    skills: list[SkillEntry]
    roles: list[str]
    locations: list[str]


class PreferencesPayload(BaseModel):
    """Validated onboarding / settings preferences payload."""

    skills: list[str] = Field(min_length=1, max_length=100)
    roles: list[str] = Field(min_length=1, max_length=20)
    locations: list[str] = Field(default_factory=list, max_length=30)
    open_to_remote: bool = True
    open_to_relocate: bool = False
    min_stipend_inr_month: int = Field(default=0, ge=0, le=500000)
    include_undisclosed_stipend: bool = True
    graduation_year: int | None = Field(default=None, ge=2020, le=2035)

    @model_validator(mode="after")
    def validate_location_or_remote(self) -> "PreferencesPayload":
        """Require at least one location or open_to_remote=True."""
        cleaned_locs = [loc.strip() for loc in self.locations if loc.strip()]
        if not cleaned_locs and not self.open_to_remote:
            raise ValueError("Select at least one location or enable Open to Remote")
        self.locations = list(dict.fromkeys(cleaned_locs))
        return self


class PreferencesResponse(BaseModel):
    """Stored user preferences returned by GET/PUT /onboarding/preferences."""

    skills: list[str]
    roles: list[str]
    locations: list[str]
    open_to_remote: bool
    open_to_relocate: bool
    min_stipend_inr_month: int
    include_undisclosed_stipend: bool
    graduation_year: int | None
    onboarding_completed: bool
    updated_at: datetime | None = None
