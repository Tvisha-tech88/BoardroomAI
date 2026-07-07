"""
Models for the boardroom discussion loop — the CEO-mediated negotiation that
runs after initial executive dispatch and before final synthesis. See
boardroom.agents.discussion for the orchestration these models support.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from boardroom.models.roles import ExecutiveRole


class DiscussionStatus(str, Enum):
    """The CEO's read of the board's state after one comparison pass."""

    CONSENSUS = "CONSENSUS"
    ACCEPTABLE_DISAGREEMENT = "ACCEPTABLE_DISAGREEMENT"
    QUESTIONS_RAISED = "QUESTIONS_RAISED"


class StopReason(str, Enum):
    """Why the discussion loop stopped — distinct from DiscussionStatus:
    status is the CEO's judgment about the *board*; this is why the *loop*
    exited, which includes a reason the CEO never asserts (running out of
    iterations)."""

    CONSENSUS = "consensus"
    ACCEPTABLE_DISAGREEMENT = "acceptable_disagreement"
    MAX_ITERATIONS_REACHED = "max_iterations_reached"


class BoardroomQuestion(BaseModel):
    """One targeted follow-up the CEO poses to a specific executive after
    finding a contradiction between their report and another's.

    also_notify names executives whose own report is implicated by the
    contradiction but who are not themselves being asked to change anything
    yet — they re-evaluate once the target has responded (see the CFO in
    the CTO/CFO example this model exists for)."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    target: ExecutiveRole = Field(..., description="Who is being asked to revise their report.")
    contradiction: str = Field(
        ..., min_length=1, max_length=500, description="What conflicts, and with whom, specifically."
    )
    question: str = Field(
        ..., min_length=1, max_length=500, description="What the CEO is asking the target to do."
    )
    also_notify: list[ExecutiveRole] = Field(
        default_factory=list,
        max_length=5,
        description="Executives who should re-evaluate their own report once the target responds.",
    )


class DiscussionAssessment(BaseModel):
    """The CEO's comparison of the current set of executive reports — run
    once per round, before deciding whether another round is needed."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    status: DiscussionStatus
    rationale: str = Field(
        ..., min_length=1, max_length=500, description="Why this status, grounded in the specific reports."
    )
    questions: list[BoardroomQuestion] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def _questions_match_status(self) -> DiscussionAssessment:
        if self.status == DiscussionStatus.QUESTIONS_RAISED and not self.questions:
            raise ValueError("status is QUESTIONS_RAISED but no questions were provided")
        if self.status != DiscussionStatus.QUESTIONS_RAISED and self.questions:
            raise ValueError(f"status is {self.status.value} but questions were provided")
        return self


class DiscussionRound(BaseModel):
    """A log entry for one full round — the CEO's assessment plus who
    actually revised as a result. Kept so the discussion is auditable
    (visible in the final report) rather than a black box that silently
    mutates reports between dispatch and synthesis."""

    model_config = ConfigDict(frozen=True)

    round_number: int = Field(..., ge=1)
    assessment: DiscussionAssessment
    revised_executives: list[ExecutiveRole] = Field(
        default_factory=list, description="Who produced a revised report during this round, in order."
    )


class BoardroomDiscussion(BaseModel):
    """The full record of the discussion loop, from first comparison to
    resolution or exhaustion."""

    model_config = ConfigDict(frozen=True)

    rounds: list[DiscussionRound]
    stopped_reason: StopReason

    @property
    def had_contradictions(self) -> bool:
        return any(r.assessment.status == DiscussionStatus.QUESTIONS_RAISED for r in self.rounds)
