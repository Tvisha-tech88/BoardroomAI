"""
BoardroomDiscussionCoordinator — the CEO-mediated contradiction-resolution
loop that runs after initial executive dispatch and before final synthesis.

The scenario this exists for: the CTO reports the MVP is technically simple;
the CFO's cost estimate implies otherwise. Nothing in the original hub-and-
spoke dispatch (PlannerAgent phase 3 — every executive reports independently,
in isolation, once) would ever surface that conflict — the CEO would just
silently synthesize around it in the final BoardRecommendation. This module
gives the CEO a chance to catch it first: compare every report, and if a real
contradiction exists, ask the executive whose claim is undermined to revise,
let the executive who raised the concern re-evaluate the revision, and repeat
until the board actually agrees (or reaches a disagreement worth tolerating,
or runs out of rounds).

Not itself an ADK BaseAgent / node in the agent tree
-------------------------------------------------------
PlannerAgent calls `BoardroomDiscussionCoordinator.run()` as one phase of its
own orchestration — the same way it calls `self.ceo.run_async(ctx)` for final
synthesis. This is a plain coordinator object (built once by build_planner,
reused across requests), not a BaseAgent, because what it needs to do doesn't
fit the "pre-declared sub_agents" shape at all: the number of turns it runs
is dynamic (depends on how many contradictions the CEO finds, each round),
so there's no fixed set of sub-agents to declare up front the way
PlannerAgent declares idea_validator/board_router/executives/ceo once at
construction.

Why fresh, self-contained agents per turn, not the persistent executives
--------------------------------------------------------------------------
Initial dispatch reuses one persistent LlmAgent per executive because each
only needs to run once, from its own static system_prompt plus whatever
ambient context its branch already makes visible. A revision turn is
different: it has to react to *this specific round's* data — the executive's
current report, the exact contradiction, the CEO's specific question — none
of which exists until the discussion is already underway, and all of which
changes every round.

Two ways to deliver that: (a) give the persistent executive agent a dynamic
InstructionProvider callback that reads session state at resolution time, or
(b) build a new, fully self-contained LlmAgent per turn whose instruction
string already has everything embedded via plain Python string formatting.
This module does (b). It costs a small LlmAgent construction per turn, but it
means a turn's entire input is visible by reading one instruction string —
nothing depends on ADK's transcript/branch-visibility machinery behaving a
particular way for a use case (sequential, mediated back-and-forth) that
isn't the parallel-fan-out one it was verified against for PlannerAgent's
phase 3. This project has already caught two real ADK-mechanics bugs by
testing rather than assuming (see the git history behind planner.py and
service.py); minimizing new reliance on unverified mechanics is worth it.

Why session.state is still the single source of truth
---------------------------------------------------------
Every turn here — comparison, revision, re-evaluation alike — is a real
LlmAgent with output_key/output_schema set, run via `.run_async(ctx)` with
its events yielded onward by PlannerAgent. That is what makes state durable:
ADK only persists a turn's output when it arrives via
`Event.actions.state_delta`, applied by the session service that processes
the yielded event — a direct `ctx.session.state[key] = value` assignment
does not survive (caught once already; see test history). A revision
overwrites `report_<role>` under the exact same key initial dispatch used,
so boardroom.service's extraction logic needs no changes to pick up
whichever report is most recent by the time the CEO synthesises.

Why every turn here runs unbranched
--------------------------------------
Initial dispatch branches each executive so they can't see each other's
*parallel, independent* first drafts (see planner.py). The discussion loop
is the opposite of parallel: it's an explicitly sequential, CEO-mediated
exchange, so there's no independence left to protect. Running every turn on
the same unbranched context the final CEO step also uses means each turn's
event becomes part of the transcript the next round's comparison (and the
final synthesis) can already see, with no extra plumbing — and it keeps the
hub-and-spoke invariant intact in spirit: executives still never call each
other directly, they only ever see what the CEO explicitly relays.

Termination
---------------
A round ends one of three ways: the CEO's comparison reports CONSENSUS or
ACCEPTABLE_DISAGREEMENT (both real judgment calls the model makes — this
code never decides "good enough" itself), or `max_iterations` is reached
while contradictions still stand. All three are distinguishable afterwards
via `BoardroomDiscussion.stopped_reason` — "the board agreed" and "we ran
out of rounds" are different outcomes and must never be presented as if they
were the same thing.

Testability seam
--------------------
`agent_factory` exists solely so tests can substitute a scripted fake in
place of a real Gemini-backed LlmAgent — "do not fake responses" governs the
production code path (the default factory builds real ADK LlmAgents that
make real calls), not the test suite, which needs *some* way to verify the
loop's actual control flow (does it stop on CONSENSUS? does max_iterations
actually cap it? does a revision's report actually overwrite state?) without
a network call for every turn of every test.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event
from pydantic import BaseModel, ValidationError

from boardroom.agents.executives import EXECUTIVE_REGISTRY
from boardroom.config.prompts import (
    ceo_discussion_prompt,
    executive_reevaluation_prompt,
    executive_revision_prompt,
)
from boardroom.config.settings import Settings
from boardroom.config.settings import settings as default_settings
from boardroom.models.discussion import (
    BoardroomDiscussion,
    BoardroomQuestion,
    DiscussionAssessment,
    DiscussionRound,
    DiscussionStatus,
    StopReason,
)
from boardroom.models.plan import BoardPlan
from boardroom.models.reports import ExecutiveReport
from boardroom.models.roles import ExecutiveRole

_ROLE_PROMPTS: dict[ExecutiveRole, str] = {cls.role: cls.system_prompt for cls in EXECUTIVE_REGISTRY}

_ASSESSMENT_STATE_KEY = "boardroom_discussion_assessment"

AgentFactory = Callable[..., LlmAgent]


class DiscussionError(Exception):
    """The discussion loop could not read or produce a valid turn output."""


def _default_agent_factory(**kwargs: Any) -> LlmAgent:
    return LlmAgent(**kwargs)


class BoardroomDiscussionCoordinator:
    """See module docstring for the full architecture and reasoning."""

    def __init__(
        self,
        *,
        settings: Settings = default_settings,
        max_iterations: int = 2,
        agent_factory: AgentFactory = _default_agent_factory,
    ) -> None:
        self.settings = settings
        self.max_iterations = max_iterations
        self._agent_factory = agent_factory

    async def run(
        self, ctx: InvocationContext, plan: BoardPlan
    ) -> AsyncIterator[Event | BoardroomDiscussion]:
        """
        Run the discussion loop to completion.

        This is an async generator, not a coroutine returning a plain
        (record, events) tuple — deliberately, and not how the first version
        of this method worked. Every ADK turn's output only becomes durably
        readable from session.state once the Runner processes the event
        carrying its state_delta, and the Runner only ever sees events that
        are actually yielded all the way up the call chain. Collecting a
        turn's events into a local list and reading state immediately
        afterward (what this method originally did) reads state that hasn't
        been applied yet, because nothing has yielded those events to the
        Runner in the meantime — caught by test_discussion.py's integration
        test actually failing against a real Runner, not by inspection.
        Yielding here immediately, with PlannerAgent re-yielding each item
        onward as it arrives, is what makes the very next line (reading what
        the previous turn just wrote) correct.

        Yields every Event produced by every turn, then exactly one final
        BoardroomDiscussion once the loop concludes — the same
        "updates-then-one-final-result" convention boardroom.service.
        run_boardroom already uses for BoardProgress/BoardResult.
        """
        rounds: list[DiscussionRound] = []
        reports = self._read_reports(ctx, plan.required_executives)
        stop_reason = StopReason.MAX_ITERATIONS_REACHED

        for round_number in range(1, self.max_iterations + 1):
            assessment: DiscussionAssessment | None = None
            async for item in self._run_comparison(ctx, reports, round_number):
                if isinstance(item, Event):
                    yield item
                else:
                    assessment = item
            assert assessment is not None  # _run_comparison always yields exactly one non-Event item

            if assessment.status != DiscussionStatus.QUESTIONS_RAISED:
                rounds.append(DiscussionRound(round_number=round_number, assessment=assessment))
                stop_reason = (
                    StopReason.CONSENSUS
                    if assessment.status == DiscussionStatus.CONSENSUS
                    else StopReason.ACCEPTABLE_DISAGREEMENT
                )
                break

            revised: list[ExecutiveRole] = []
            async for item in self._resolve_questions(ctx, assessment.questions, reports, round_number):
                if isinstance(item, Event):
                    yield item
                else:
                    revised = item
            rounds.append(
                DiscussionRound(round_number=round_number, assessment=assessment, revised_executives=revised)
            )

        yield BoardroomDiscussion(rounds=rounds, stopped_reason=stop_reason)

    async def _resolve_questions(
        self,
        ctx: InvocationContext,
        questions: list[BoardroomQuestion],
        reports: dict[ExecutiveRole, ExecutiveReport],
        round_number: int,
    ) -> AsyncIterator[Event | list[ExecutiveRole]]:
        revised: list[ExecutiveRole] = []
        for question in questions:
            if question.target not in reports:
                raise DiscussionError(
                    f"CEO raised a question for {question.target.value}, who was not convened for this idea"
                )
            target_report: ExecutiveReport | None = None
            async for item in self._run_revision(ctx, question, reports[question.target], round_number):
                if isinstance(item, Event):
                    yield item
                else:
                    target_report = item
            assert target_report is not None
            reports[question.target] = target_report
            revised.append(question.target)

            for peer_role in question.also_notify:
                if peer_role not in reports:
                    continue  # not convened for this idea — nothing of theirs to re-evaluate
                peer_report: ExecutiveReport | None = None
                async for item in self._run_reevaluation(
                    ctx, question, peer_role, reports[peer_role], target_report, round_number
                ):
                    if isinstance(item, Event):
                        yield item
                    else:
                        peer_report = item
                assert peer_report is not None
                reports[peer_role] = peer_report
                revised.append(peer_role)

        yield revised

    def _read_reports(
        self, ctx: InvocationContext, roles: list[ExecutiveRole]
    ) -> dict[ExecutiveRole, ExecutiveReport]:
        reports: dict[ExecutiveRole, ExecutiveReport] = {}
        for role in roles:
            key = f"report_{role.name.lower()}"
            raw = ctx.session.state.get(key)
            if raw is None:
                raise DiscussionError(f"{role.value} has no report in session state to discuss")
            try:
                reports[role] = ExecutiveReport.model_validate(raw)
            except ValidationError as exc:
                raise DiscussionError(f"{role.value}'s report in session state is invalid: {exc}") from exc
        return reports

    async def _run_comparison(
        self, ctx: InvocationContext, reports: dict[ExecutiveRole, ExecutiveReport], round_number: int
    ) -> AsyncIterator[Event | DiscussionAssessment]:
        reports_block = "\n\n".join(
            f"### {role.value}\n{report.model_dump_json(indent=2)}" for role, report in reports.items()
        )
        agent = self._agent_factory(
            name=f"ceo_discussion_round_{round_number}",
            model=self.settings.model,
            instruction=ceo_discussion_prompt(reports_block),
            output_key=_ASSESSMENT_STATE_KEY,
            output_schema=DiscussionAssessment,
        )
        async for event in agent.run_async(ctx):
            yield event
        yield self._read_output(
            ctx, _ASSESSMENT_STATE_KEY, DiscussionAssessment, f"round {round_number} comparison"
        )

    async def _run_revision(
        self,
        ctx: InvocationContext,
        question: BoardroomQuestion,
        current_report: ExecutiveReport,
        round_number: int,
    ) -> AsyncIterator[Event | ExecutiveReport]:
        role = question.target
        output_key = f"report_{role.name.lower()}"
        agent = self._agent_factory(
            name=f"{role.name.lower()}_revision_round_{round_number}",
            model=self.settings.model,
            instruction=executive_revision_prompt(
                role,
                _ROLE_PROMPTS[role],
                current_report.model_dump_json(indent=2),
                question.contradiction,
                question.question,
            ),
            output_key=output_key,
            output_schema=ExecutiveReport,
        )
        async for event in agent.run_async(ctx):
            yield event
        yield self._read_output(ctx, output_key, ExecutiveReport, f"{role.value} revision")

    async def _run_reevaluation(
        self,
        ctx: InvocationContext,
        question: BoardroomQuestion,
        peer_role: ExecutiveRole,
        peer_current_report: ExecutiveReport,
        target_revised_report: ExecutiveReport,
        round_number: int,
    ) -> AsyncIterator[Event | ExecutiveReport]:
        output_key = f"report_{peer_role.name.lower()}"
        agent = self._agent_factory(
            name=f"{peer_role.name.lower()}_reevaluation_round_{round_number}",
            model=self.settings.model,
            instruction=executive_reevaluation_prompt(
                peer_role,
                _ROLE_PROMPTS[peer_role],
                peer_current_report.model_dump_json(indent=2),
                question.target,
                target_revised_report.model_dump_json(indent=2),
                question.contradiction,
            ),
            output_key=output_key,
            output_schema=ExecutiveReport,
        )
        async for event in agent.run_async(ctx):
            yield event
        yield self._read_output(ctx, output_key, ExecutiveReport, f"{peer_role.value} re-evaluation")

    def _read_output(
        self, ctx: InvocationContext, key: str, model: type[BaseModel], label: str
    ) -> Any:
        raw = ctx.session.state.get(key)
        if raw is None:
            raise DiscussionError(f"{label} did not populate session state under '{key}'")
        try:
            return model.model_validate(raw)
        except ValidationError as exc:
            raise DiscussionError(f"{label} produced invalid output: {exc}") from exc
