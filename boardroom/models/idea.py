from pydantic import BaseModel, Field


class IdeaSubmission(BaseModel):
    """Raw input from the user."""

    title: str = Field(..., description="Short name for the idea or product")
    description: str = Field(..., description="Full description of the idea (1-5 paragraphs)")
    industry: str | None = Field(None, description="Industry vertical, if known")
    target_market: str | None = Field(None, description="Primary target customer segment")
    stage: str | None = Field(
        None,
        description="Current stage: 'idea', 'prototype', 'mvp', 'growth'",
    )


class EnrichedIdea(BaseModel):
    """Validated and enriched version produced by the IdeaValidator agent."""

    title: str
    description: str
    value_proposition: str = Field(..., description="Core value proposition in one sentence")
    industry: str
    target_market: str
    stage: str
    ambiguities: list[str] = Field(
        default_factory=list,
        description="Open questions executives should probe",
    )
