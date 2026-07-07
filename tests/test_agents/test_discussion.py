"""
Integration tests for BoardroomDiscussionCoordinator: drives it through a
real ADK Runner + InMemorySessionService (same technique as test_planner.py),
with every turn played by a scripted fake keyed by that turn's own agent
name. This is what actually caught the coordinator's first real bug: an
earlier version collected each turn's events into a list and read the
resulting session state immediately afterward, before those events had ever
been yielded to (and thus processed by) the Runner — so the state it read
was stale. That's exactly the kind of mistake "looks right on inspection"
does not catch, which is why this suite runs everything through a real
Runner rather than calling coordinator methods directly.
"""

from typing import Any

import pytest
from google.adk.agents import BaseAgent, LlmAgent
from google.adk.events import Event, EventActions
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types

from boardroom.agents.discussion import BoardroomDiscussionCoordinator, DiscussionError
from boardroom.models.discussion import StopReason
from boardroom.models.plan import BoardPlan
from boardroom.models.roles import ExecutiveRole

_APP = "test"
_USER = "u"


def _report(role: str, summary: str, confidence: float = 0.8) -> dict:
    return {
        "executive_name": role,
        "summary": summary,
        "findings": [f"A finding from {role}."],
        "recommendations": [f"A recommendation from {role}."],
        "confidence_score": confidence,
        "next_actions": [f"A next action from {role}."],
    }


class _ScriptedLlmAgent(LlmAgent):
    """Returns a pre-scripted response looked up by this agent's own name —
    the coordinator names each turn deterministically
    (ceo_discussion_round_N, <role>_revision_round_N,
    <role>_reevaluation_round_N), so a test can script an entire multi-round
    discussion up front."""

    script: Any
    calls: Any

    def __init__(self, *, name, model, instruction, output_key, output_schema, script, calls):
        super().__init__(
            name=name,
            model=model,
            instruction=instruction,
            output_key=output_key,
            output_schema=output_schema,
            script=script,
            calls=calls,
        )

    async def _run_async_impl(self, ctx):
        self.calls.append(self.name)
        value = self.script[self.name]
        yield Event(
            author=self.name,
            branch=ctx.branch,
            actions=EventActions(state_delta={self.output_key: value}),
        )


class _DiscussionHarness(BaseAgent):
    """Minimal root agent whose only job is to run the coordinator through a
    real Runner and stash the final BoardroomDiscussion where the test can
    read it afterward — mirrors exactly how PlannerAgent itself consumes
    coordinator.run()."""

    coordinator: BoardroomDiscussionCoordinator
    plan: BoardPlan
    result: Any = None

    def __init__(self, *, coordinator, plan):
        super().__init__(name="test_harness", coordinator=coordinator, plan=plan)

    async def _run_async_impl(self, ctx):
        async for item in self.coordinator.run(ctx, self.plan):
            if isinstance(item, Event):
                yield item
            else:
                self.result = item


async def _run_harness(coordinator: BoardroomDiscussionCoordinator, plan: BoardPlan, initial_state: dict):
    harness = _DiscussionHarness(coordinator=coordinator, plan=plan)
    session_service = InMemorySessionService()
    await session_service.create_session(app_name=_APP, user_id=_USER, session_id="s", state=initial_state)
    runner = Runner(app_name=_APP, agent=harness, session_service=session_service)
    message = genai_types.Content(role="user", parts=[genai_types.Part.from_text(text="go")])
    async for _event in runner.run_async(user_id=_USER, session_id="s", new_message=message):
        pass
    session = await session_service.get_session(app_name=_APP, user_id=_USER, session_id="s")
    return harness.result, session.state


def _plan(roles: list[ExecutiveRole]) -> BoardPlan:
    return BoardPlan(category="Test", required_executives=roles, rationale="test")


async def test_consensus_stops_after_one_round_with_no_revisions():
    plan = _plan([ExecutiveRole.CTO, ExecutiveRole.CFO])
    initial_state = {
        "report_cto": _report("CTO", "The MVP is technically simple."),
        "report_cfo": _report("CFO", "The budget comfortably covers this scope."),
    }
    script = {
        "ceo_discussion_round_1": {
            "status": "CONSENSUS",
            "rationale": "Both reports agree the scope is small and affordable.",
            "questions": [],
        },
    }
    calls: list = []
    coordinator = BoardroomDiscussionCoordinator(
        agent_factory=lambda **kw: _ScriptedLlmAgent(**kw, script=script, calls=calls)
    )

    discussion, state = await _run_harness(coordinator, plan, initial_state)

    assert discussion.stopped_reason == StopReason.CONSENSUS
    assert len(discussion.rounds) == 1
    assert calls == ["ceo_discussion_round_1"]
    # Reports must be untouched — no revision agent should ever have run.
    assert state["report_cto"] == initial_state["report_cto"]


async def test_contradiction_triggers_revision_then_reaches_consensus():
    """The CTO/CFO example from the task: CEO spots a contradiction, asks
    CTO to revise, CFO re-evaluates, then round 2 finds consensus."""
    plan = _plan([ExecutiveRole.CTO, ExecutiveRole.CFO])
    initial_state = {
        "report_cto": _report("CTO", "The MVP is technically simple.", confidence=0.9),
        "report_cfo": _report("CFO", "The estimated cost exceeds the available budget.", confidence=0.7),
    }
    revised_cto = _report("CTO", "Revised: a simplified architecture now fits the budget.", confidence=0.75)
    revised_cfo = _report("CFO", "Revised: the simplified architecture now fits within budget.", confidence=0.8)
    script = {
        "ceo_discussion_round_1": {
            "status": "QUESTIONS_RAISED",
            "rationale": "CTO calls the build simple while CFO's cost estimate implies otherwise.",
            "questions": [
                {
                    "target": "CTO",
                    "contradiction": "CTO says the MVP is simple; CFO's cost estimate implies real complexity.",
                    "question": "Revise your architecture assessment accounting for CFO's budget constraint.",
                    "also_notify": ["CFO"],
                }
            ],
        },
        "cto_revision_round_1": revised_cto,
        "cfo_reevaluation_round_1": revised_cfo,
        "ceo_discussion_round_2": {
            "status": "CONSENSUS",
            "rationale": "The revised architecture now fits the CFO's budget; no contradiction remains.",
            "questions": [],
        },
    }
    calls: list = []
    coordinator = BoardroomDiscussionCoordinator(
        agent_factory=lambda **kw: _ScriptedLlmAgent(**kw, script=script, calls=calls)
    )

    discussion, state = await _run_harness(coordinator, plan, initial_state)

    assert discussion.stopped_reason == StopReason.CONSENSUS
    assert len(discussion.rounds) == 2
    assert discussion.rounds[0].revised_executives == [ExecutiveRole.CTO, ExecutiveRole.CFO]
    assert discussion.rounds[1].revised_executives == []
    assert calls == [
        "ceo_discussion_round_1",
        "cto_revision_round_1",
        "cfo_reevaluation_round_1",
        "ceo_discussion_round_2",
    ]

    # The whole point: session.state must hold the *revised* reports, not
    # the originals — proving each turn's state_delta was actually applied
    # (by the Runner processing the yielded event) before the next turn ran.
    assert state["report_cto"] == revised_cto
    assert state["report_cfo"] == revised_cfo


async def test_max_iterations_caps_an_unresolved_discussion():
    plan = _plan([ExecutiveRole.CTO])
    initial_state = {"report_cto": _report("CTO", "Original claim, stated at sufficient length.")}

    def always_raises_a_question(round_number: int) -> dict:
        return {
            "status": "QUESTIONS_RAISED",
            "rationale": "Still unresolved.",
            "questions": [
                {
                    "target": "CTO",
                    "contradiction": "Still contradicts itself.",
                    "question": "Please revise again.",
                    "also_notify": [],
                }
            ],
        }

    script = {
        "ceo_discussion_round_1": always_raises_a_question(1),
        "cto_revision_round_1": _report("CTO", "Revision 1, stated at sufficient length here."),
        "ceo_discussion_round_2": always_raises_a_question(2),
        "cto_revision_round_2": _report("CTO", "Revision 2, stated at sufficient length here."),
    }
    calls: list = []
    coordinator = BoardroomDiscussionCoordinator(
        max_iterations=2,
        agent_factory=lambda **kw: _ScriptedLlmAgent(**kw, script=script, calls=calls),
    )

    discussion, _state = await _run_harness(coordinator, plan, initial_state)

    assert discussion.stopped_reason == StopReason.MAX_ITERATIONS_REACHED
    assert len(discussion.rounds) == 2
    # A 3rd round must never have been attempted.
    assert "ceo_discussion_round_3" not in calls


async def test_question_for_unconvened_executive_raises_discussion_error():
    plan = _plan([ExecutiveRole.CTO])  # Legal was never convened
    initial_state = {"report_cto": _report("CTO", "A claim stated at sufficient length here.")}
    script = {
        "ceo_discussion_round_1": {
            "status": "QUESTIONS_RAISED",
            "rationale": "Hallucinated a contradiction involving an uninvited executive.",
            "questions": [
                {
                    "target": "Legal",
                    "contradiction": "Some contradiction.",
                    "question": "Revise.",
                    "also_notify": [],
                }
            ],
        },
    }
    calls: list = []
    coordinator = BoardroomDiscussionCoordinator(
        agent_factory=lambda **kw: _ScriptedLlmAgent(**kw, script=script, calls=calls)
    )

    with pytest.raises(DiscussionError):
        await _run_harness(coordinator, plan, initial_state)
