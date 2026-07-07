"""
Integration test for run_boardroom(): drives it with a fake PlannerAgent
(no real Gemini calls) through a real ADK Runner, verifying the progress
stream and final BoardResult extraction actually work end-to-end.
"""

from typing import Any

import pytest
from google.adk.agents import LlmAgent
from google.adk.events import Event, EventActions

from boardroom.agents.discussion import BoardroomDiscussionCoordinator
from boardroom.agents.planner import PlannerAgent
from boardroom.config.settings import Settings
from boardroom.models.idea import IdeaSubmission
from boardroom.models.roles import ExecutiveRole
from boardroom.service import (
    BoardProgress,
    BoardResult,
    BoardroomError,
    MeetingPhase,
    run_boardroom,
)

ENRICHED_IDEA = {
    "title": "MedSync AI",
    "description": "Predicts hospital bed availability 48 hours in advance.",
    "value_proposition": "Reduce hospital discharge delays using predictive AI.",
    "industry": "HealthTech",
    "target_market": "Hospital administrators",
    "stage": "idea",
    "ambiguities": ["Which EHR systems must be supported?"],
}

BOARD_PLAN = {
    "category": "HealthTech SaaS",
    "required_executives": ["CTO", "CFO"],
    "rationale": "Only technical and financial feasibility are relevant here.",
}


def _report(role: str) -> dict:
    return {
        "executive_name": role,
        "summary": "A sufficiently long decision-oriented summary for testing purposes here.",
        "findings": ["A neutral finding."],
        "recommendations": ["Do the sensible thing."],
        "confidence_score": 0.8,
        "next_actions": ["Take the obvious next step."],
    }


BOARD_RECOMMENDATION = {
    "executive_summary": "A promising idea with manageable risk, per the CTO and CFO reports.",
    "board_vote": [
        {"executive": "CTO", "stance": "SUPPORT", "rationale": "Technically feasible."},
        {"executive": "CFO", "stance": "CAUTION", "rationale": "Sales cycle risk noted."},
    ],
    "key_risks": [{"description": "Integration complexity.", "severity": "MEDIUM"}],
    "critical_assumptions": ["Assumes a design-partner hospital can be recruited."],
    "recommendation": {
        "verdict": "PILOT",
        "rationale": "Sufficiently strong feasibility signal to justify a narrow pilot phase.",
        "conditions": ["Signed LOI from one pilot hospital."],
    },
    "confidence": 0.75,
    "action_plan": ["Recruit a pilot hospital."],
}


class _FakeLlmAgent(LlmAgent):
    fake_output_value: Any
    calls: Any

    def __init__(self, name: str, output_key: str, fake_output_value: Any, calls: list):
        super().__init__(
            name=name,
            model="fake-model",
            instruction="unused",
            output_key=output_key,
            fake_output_value=fake_output_value,
            calls=calls,
        )

    async def _run_async_impl(self, ctx):  # noqa: ANN001
        self.calls.append(self.name)
        yield Event(
            author=self.name,
            branch=ctx.branch,
            actions=EventActions(state_delta={self.output_key: self.fake_output_value}),
        )


def _consensus_agent_factory(**kwargs) -> LlmAgent:
    """A discussion agent_factory that always reports CONSENSUS immediately
    — this test is about run_boardroom's progress/result extraction, not
    the discussion loop itself (see test_discussion.py for that)."""
    return _FakeLlmAgent(
        kwargs["name"],
        kwargs["output_key"],
        {"status": "CONSENSUS", "rationale": "No contradictions found.", "questions": []},
        calls=[],
    )


def _build_fake_planner() -> PlannerAgent:
    calls: list = []
    idea_validator = _FakeLlmAgent("idea_validator", "enriched_idea", ENRICHED_IDEA, calls)
    board_router = _FakeLlmAgent("board_router", "board_plan", BOARD_PLAN, calls)
    executives = {
        role: _FakeLlmAgent(
            f"{role.name.lower()}_agent", f"report_{role.name.lower()}", _report(role.value), calls
        )
        for role in ExecutiveRole
    }
    discussion = BoardroomDiscussionCoordinator(agent_factory=_consensus_agent_factory)
    ceo = _FakeLlmAgent("ceo_agent", "board_recommendation", BOARD_RECOMMENDATION, calls)
    return PlannerAgent(
        idea_validator=idea_validator,
        board_router=board_router,
        executives=executives,
        discussion=discussion,
        ceo=ceo,
    )


async def test_run_boardroom_yields_progress_then_result():
    planner = _build_fake_planner()
    idea = IdeaSubmission(title="MedSync AI", description="A hospital bed prediction tool.")

    items = [item async for item in run_boardroom(idea, planner=planner)]

    progress_items = [item for item in items if isinstance(item, BoardProgress)]
    results = [item for item in items if isinstance(item, BoardResult)]

    assert len(results) == 1
    result = results[0]
    assert set(result.reports.keys()) == {ExecutiveRole.CTO, ExecutiveRole.CFO}
    assert result.recommendation.recommendation.verdict.value == "PILOT"
    assert result.plan.category == "HealthTech SaaS"
    assert result.idea.title == "MedSync AI"

    phases_seen = [p.phase for p in progress_items]
    assert phases_seen[0] == MeetingPhase.ENRICHING
    assert MeetingPhase.ROUTING in phases_seen
    assert MeetingPhase.DELIBERATING in phases_seen
    assert MeetingPhase.SYNTHESIZING in phases_seen

    final_deliberating = [p for p in progress_items if p.phase == MeetingPhase.DELIBERATING][-1]
    assert set(final_deliberating.completed_executives) == {ExecutiveRole.CTO, ExecutiveRole.CFO}


async def test_run_boardroom_fails_fast_without_api_key_on_the_real_path():
    """No `planner` injected here — this is the real path (build_planner
    would run), which is exactly where a missing key must be caught before
    any Gemini call is attempted, not after."""
    idea = IdeaSubmission(title="Test", description="A test idea for the missing-key path.")
    no_key_settings = Settings(google_api_key="")

    with pytest.raises(BoardroomError, match="GOOGLE_API_KEY is not configured"):
        async for _item in run_boardroom(idea, settings=no_key_settings):
            pass
