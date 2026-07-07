"""
Tests for PlannerAgent (top-level orchestrator).

test_planner_construction is a pure wiring smoke test.

test_planner_dispatches_only_required_executives is a real integration test:
it drives PlannerAgent through an actual ADK Runner + InMemorySessionService
(the same technique boardroom.agents.executives.base uses), with every
sub-agent replaced by a fake LlmAgent subclass that skips the real Gemini
call. This proves the dynamic-dispatch and branch-isolation logic actually
behaves as designed, rather than just trusting a reading of the ADK source.
"""

from collections.abc import AsyncGenerator
from types import SimpleNamespace
from typing import Any

import pytest
from google.adk.agents import LlmAgent
from google.adk.events import Event, EventActions
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types

from boardroom.agents.discussion import BoardroomDiscussionCoordinator
from boardroom.agents.executives import EXECUTIVE_REGISTRY
from boardroom.agents.planner import PlannerAgent, PlannerError, build_planner
from boardroom.models.plan import BoardPlan
from boardroom.models.roles import ExecutiveRole


class _FakeLlmAgent(LlmAgent):
    """An LlmAgent subclass that never calls Gemini — it just records that
    it ran and writes a fixed value to session state under its output_key.
    Subclassing LlmAgent (rather than BaseAgent directly) keeps PlannerAgent's
    real field types (LlmAgent) satisfied, so this is a true drop-in fake."""

    fake_output_value: Any
    # Typed Any (not list[...]) deliberately: pydantic v2 copies list-typed
    # fields on validation, so a plain `list` annotation here would silently
    # give each fake agent its own copy, and the caller's `calls` reference
    # would never see appends made inside _run_async_impl.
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

    async def _run_async_impl(self, ctx) -> AsyncGenerator[Event, None]:  # noqa: ANN001
        self.calls.append((self.name, ctx.branch))
        # State must travel via actions.state_delta, not a direct mutation of
        # ctx.session.state — ADK's session service only durably applies
        # state changes through append_event's delta processing (confirmed
        # against sessions/base_session_service.py); this mirrors exactly
        # what the real LlmAgent does for output_key (llm_agent.py).
        yield Event(
            author=self.name,
            branch=ctx.branch,
            actions=EventActions(state_delta={self.output_key: self.fake_output_value}),
        )


def _consensus_agent_factory(**kwargs) -> LlmAgent:
    """A discussion agent_factory that always reports CONSENSUS immediately,
    with no LLM call and without touching the dispatch-tracking `calls`
    list — these tests are about dispatch, not the discussion loop itself
    (see test_discussion.py for that)."""
    return _FakeLlmAgent(
        kwargs["name"],
        kwargs["output_key"],
        {"status": "CONSENSUS", "rationale": "No contradictions found.", "questions": []},
        calls=[],
    )


def _build_fake_planner(required: list[ExecutiveRole]) -> tuple[PlannerAgent, list]:
    calls: list = []

    idea_validator = _FakeLlmAgent("idea_validator", "enriched_idea", {"title": "Test Idea"}, calls)

    plan = BoardPlan(
        category="Consumer App",
        required_executives=required,
        rationale="Only these domains are relevant to this idea.",
    )
    board_router = _FakeLlmAgent(
        "board_router", "board_plan", plan.model_dump(mode="json"), calls
    )

    def _fake_report(role: ExecutiveRole) -> dict:
        return {
            "executive_name": role.value,
            "summary": "A sufficiently long placeholder summary for test purposes only.",
            "findings": ["A placeholder finding."],
            "recommendations": ["A placeholder recommendation."],
            "confidence_score": 0.8,
            "next_actions": ["A placeholder next action."],
        }

    executives = {
        role: _FakeLlmAgent(
            f"{role.name.lower()}_agent", f"report_{role.name.lower()}", _fake_report(role), calls
        )
        for role in ExecutiveRole
    }

    discussion = BoardroomDiscussionCoordinator(agent_factory=_consensus_agent_factory)
    ceo = _FakeLlmAgent("ceo_agent", "board_recommendation", {"final": True}, calls)

    planner = PlannerAgent(
        idea_validator=idea_validator,
        board_router=board_router,
        executives=executives,
        discussion=discussion,
        ceo=ceo,
    )
    return planner, calls


def test_planner_construction():
    planner = build_planner()
    assert planner.name == "planner"
    # idea_validator + board_router + one per registered executive + ceo
    assert len(planner.sub_agents) == 2 + len(EXECUTIVE_REGISTRY) + 1
    assert set(planner.executives.keys()) == {cls.role for cls in EXECUTIVE_REGISTRY}


async def test_planner_dispatches_only_required_executives():
    planner, calls = _build_fake_planner(required=[ExecutiveRole.CTO, ExecutiveRole.CFO])

    session_service = InMemorySessionService()
    await session_service.create_session(app_name="test", user_id="u", session_id="s")
    runner = Runner(app_name="test", agent=planner, session_service=session_service)

    message = genai_types.Content(role="user", parts=[genai_types.Part.from_text(text="idea")])
    async for _event in runner.run_async(user_id="u", session_id="s", new_message=message):
        pass

    called_names = {name for name, _branch in calls}
    assert called_names == {"idea_validator", "board_router", "cto_agent", "cfo_agent", "ceo_agent"}

    session = await session_service.get_session(app_name="test", user_id="u", session_id="s")
    assert "report_cto" in session.state
    assert "report_cfo" in session.state
    for skipped in ("report_cmo", "report_cpo", "report_legal", "report_risk"):
        assert skipped not in session.state


async def test_planner_branches_executives_but_not_other_phases():
    planner, calls = _build_fake_planner(required=[ExecutiveRole.CTO, ExecutiveRole.CFO])

    session_service = InMemorySessionService()
    await session_service.create_session(app_name="test", user_id="u", session_id="s")
    runner = Runner(app_name="test", agent=planner, session_service=session_service)

    message = genai_types.Content(role="user", parts=[genai_types.Part.from_text(text="idea")])
    async for _event in runner.run_async(user_id="u", session_id="s", new_message=message):
        pass

    branches = dict(calls)
    assert branches["idea_validator"] is None
    assert branches["board_router"] is None
    assert branches["ceo_agent"] is None
    assert branches["cto_agent"] not in (None, branches["cfo_agent"])
    assert branches["cfo_agent"] is not None


def test_read_plan_missing_raises_planner_error():
    planner, _calls = _build_fake_planner(required=[ExecutiveRole.CTO])
    ctx = SimpleNamespace(session=SimpleNamespace(state={}))

    with pytest.raises(PlannerError):
        planner._read_plan(ctx)


def test_read_plan_invalid_raises_planner_error():
    planner, _calls = _build_fake_planner(required=[ExecutiveRole.CTO])
    ctx = SimpleNamespace(session=SimpleNamespace(state={"board_plan": {"category": "x"}}))

    with pytest.raises(PlannerError):
        planner._read_plan(ctx)
