"""BoardPlan — the planner's own decision about how to convene the board."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from boardroom.models.roles import ExecutiveRole


class BoardPlan(BaseModel):
    """
    The planner's triage decision for one idea: what kind of startup this is,
    and which board seats are actually relevant to evaluating it.

    Produced by a dedicated LLM call (see config.prompts.BOARD_ROUTER_PROMPT)
    that runs after idea enrichment and before any executive is invoked. The
    planner reads this to decide *who* gets dispatched — it never evaluates
    the idea itself, so this model deliberately has no verdict, score, or
    recommendation field.

    "Missing information" is not duplicated here: EnrichedIdea.ambiguities
    (produced one step earlier, by the idea validator) already is that —
    re-asking the same question in this model would just be two fields for
    one concept.
    """

    model_config = ConfigDict(frozen=True)

    category: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="A short startup category label, e.g. 'HealthTech SaaS'.",
    )
    required_executives: list[ExecutiveRole] = Field(
        ...,
        min_length=1,
        description="Which board seats should evaluate this idea.",
    )
    rationale: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Why these seats — and not the others — were selected.",
    )

    @field_validator("required_executives")
    @classmethod
    def _no_duplicate_roles(cls, value: list[ExecutiveRole]) -> list[ExecutiveRole]:
        if len(value) != len(set(value)):
            raise ValueError("required_executives must not contain duplicate roles")
        return value
