"""Tests for BoardPlan — the planner's own (non-evaluative) output schema."""

import pytest
from pydantic import ValidationError

from boardroom.models.plan import BoardPlan
from boardroom.models.roles import ExecutiveRole


def test_board_plan_valid():
    plan = BoardPlan(
        category="HealthTech SaaS",
        required_executives=[ExecutiveRole.CTO, ExecutiveRole.LEGAL],
        rationale="Data handling and technical feasibility are the key questions here.",
    )
    assert plan.required_executives == [ExecutiveRole.CTO, ExecutiveRole.LEGAL]


def test_board_plan_requires_at_least_one_executive():
    with pytest.raises(ValidationError):
        BoardPlan(category="HealthTech SaaS", required_executives=[], rationale="x")


def test_board_plan_rejects_duplicate_executives():
    with pytest.raises(ValidationError):
        BoardPlan(
            category="HealthTech SaaS",
            required_executives=[ExecutiveRole.CTO, ExecutiveRole.CTO],
            rationale="x",
        )


def test_board_plan_has_no_evaluative_fields():
    """The planner must not be able to emit a verdict/score/recommendation —
    enforced structurally, not just by prompt instruction."""
    assert set(BoardPlan.model_fields.keys()) == {"category", "required_executives", "rationale"}
