"""
PlannerAgent — the top-level orchestrator.

Why a custom BaseAgent and not SequentialAgent/ParallelAgent
--------------------------------------------------------------
Earlier phases of this project wired IdeaValidator -> ParallelAgent(all six
executives) -> CEO using ADK's built-in SequentialAgent/ParallelAgent. That
composition is *static*: the set of sub_agents and their arrangement is fixed
at construction time. But "determine required executive agents" means the
set of executives that actually run has to be decided *per idea*, at
runtime, from the output of an LLM call — something a static composition
cannot express. (ParallelAgent and SequentialAgent are also deprecated in
the installed google-adk version — one more reason not to lean on them.)

ADK's documented answer for this is exactly what's here: a custom
BaseAgent subclass that drives its own control flow inside
_run_async_impl, invoking whichever of its declared sub_agents it decides
to, in whatever order, using plain Python. All sub_agents are still
declared up front (constructor argument, passed to super().__init__ as
sub_agents=[...]) so ADK's tracing/parent-agent bookkeeping is correct —
_run_async_impl just chooses which of them to actually call.

The five phases, and why the order is fixed
---------------------------------------------
  1. idea_validator  — enrich the raw idea; surface missing information as
     EnrichedIdea.ambiguities.
  2. board_router     — decide startup category + required_executives
     (BoardPlan). The planner's own output has no verdict/score/
     recommendation field at all (see boardroom.models.plan.BoardPlan) —
     it is structurally incapable of "answering the user's question",
     not just instructed not to.
  3. the required executives — dispatched concurrently, in isolation.
  4. discussion        — the CEO compares every report and, if a real
     contradiction exists, mediates a revision round before synthesis (see
     boardroom.agents.discussion.BoardroomDiscussionCoordinator — the full
     architecture for this phase lives there, not here).
  5. ceo              — synthesises whichever reports stand after phase 4.

This order is fixed by data dependency, not chosen per idea: you cannot
route before the idea is enriched, dispatch before routing decides who,
or synthesise before reports exist. What *does* vary per idea is which
executives populate phase 3 — that's the one real per-idea decision, and
it's exactly what board_router makes.

Execution order *within* phase 3 is always parallel. Executives never see
each other's output (hub-and-spoke — see ROADMAP.md's design invariants),
and nothing produced by one executive is an input to another, so there is
no dependency that would ever justify running them sequentially. "Execution
order" as a per-idea decision therefore applies to *which phase a seat
belongs to* (always phase 3) and *which seats exist in phase 3 at all*
(board_router's call) — not to ordering within it.

How isolation and visibility actually work (verified against the
installed google-adk source, not assumed)
------------------------------------------
Sub-agents don't get their own branch automatically — the caller sets
InvocationContext.branch before invoking a child; ADK's own (deprecated)
ParallelAgent does exactly this via a private helper before calling
sub_agent.run_async(). _run_branched below reimplements that same
technique: each selected executive runs on a context copy branched as
f"{self.name}.{executive.name}".

ADK's branch-visibility rule (google.adk.flows.llm_flows.contents) is:
an event is visible to an agent whose own branch is empty, OR whose
branch equals/extends the event's branch. Concretely:
  - idea_validator and board_router run on the *unbranched* context, so
    their output is visible to everyone.
  - Each executive runs on its own branch, so executives never see each
    other's output — the same hub-and-spoke guarantee the old static
    ParallelAgent gave, preserved deliberately.
  - discussion and ceo both run on the same unbranched context used for
    phases 1-2 (not branched), so per the rule above (empty branch => sees
    everything) each can see every executive's branch-tagged report. This
    is where reports converge — agents still never call each other
    directly; everything flows through shared session state and the CEO
    (in the discussion phase, then again in final synthesis).

Concurrency: sub-agent event streams are fully drained via asyncio.gather
rather than reimplementing ADK's live interleaving queue (used internally
by ParallelAgent). This project doesn't yet stream partial executive
output to the UI (frontend/app.py's pipeline call is still a stub), so
batch-then-yield is the simpler correct choice for now; switching to live
interleaving later is a contained change to _run_branched only.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from pydantic import ValidationError

from boardroom.agents.ceo import build_ceo_agent
from boardroom.agents.discussion import BoardroomDiscussionCoordinator
from boardroom.agents.executives import EXECUTIVE_REGISTRY
from boardroom.config.prompts import BOARD_ROUTER_PROMPT, IDEA_VALIDATOR_PROMPT
from boardroom.config.settings import Settings
from boardroom.config.settings import settings as default_settings
from boardroom.models.discussion import BoardroomDiscussion
from boardroom.models.plan import BoardPlan
from boardroom.models.roles import ExecutiveRole


class PlannerError(Exception):
    """The planner could not produce or read a valid BoardPlan."""


class PlannerAgent(BaseAgent):
    """See module docstring for the full phase breakdown and the reasoning
    behind every orchestration decision."""

    idea_validator: LlmAgent
    board_router: LlmAgent
    executives: dict[ExecutiveRole, LlmAgent]
    discussion: BoardroomDiscussionCoordinator
    ceo: LlmAgent

    def __init__(
        self,
        *,
        name: str = "planner",
        idea_validator: LlmAgent,
        board_router: LlmAgent,
        executives: dict[ExecutiveRole, LlmAgent],
        discussion: BoardroomDiscussionCoordinator,
        ceo: LlmAgent,
    ) -> None:
        super().__init__(
            name=name,
            idea_validator=idea_validator,
            board_router=board_router,
            executives=executives,
            discussion=discussion,
            ceo=ceo,
            # discussion isn't listed here: it's a plain coordinator object,
            # not a BaseAgent — it builds its own LlmAgents on demand (see
            # boardroom.agents.discussion), so there's no fixed node to
            # register up front the way idea_validator/board_router/ceo/each
            # executive is.
            sub_agents=[idea_validator, board_router, *executives.values(), ceo],
        )

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        # Phase 1 — enrich the idea.
        async for event in self.idea_validator.run_async(ctx):
            yield event

        # Phase 2 — the planner decides *who* evaluates this idea. It never
        # evaluates the idea itself: BoardPlan has no field that could hold
        # an opinion, a verdict, or a recommendation.
        async for event in self.board_router.run_async(ctx):
            yield event

        plan = self._read_plan(ctx)

        # Phase 3 — dispatch to exactly the required executives, concurrently.
        # Staggered start (was a single instant asyncio.gather burst): firing
        # all six requests in the same instant was tripping the Gemini free
        # tier's burst/RPM throttling even with daily quota to spare — a
        # fresh key would 429 on this phase alone. 1.5s between starts keeps
        # dispatch effectively concurrent while spreading requests out.
        # Temporary for today's demo; remove once billing raises the limits.
        selected = [self.executives[role] for role in plan.required_executives]

        async def _staggered(executive: LlmAgent, delay: float) -> list[Event]:
            if delay:
                await asyncio.sleep(delay)
            return await self._run_branched(executive, ctx)

        event_batches = await asyncio.gather(
            *(_staggered(executive, i * 1.5) for i, executive in enumerate(selected))
        )
        for events in event_batches:
            for event in events:
                yield event

        # Phase 4 — the CEO compares every report and mediates a revision
        # round if a real contradiction exists (see
        # boardroom.agents.discussion for the full loop). Runs unbranched,
        # like the CEO's final synthesis below, so it can see every report
        # and so its own turns are visible to that final synthesis in turn.
        #
        # discussion.run() is itself an async generator, not a coroutine
        # returning a batched (record, events) pair — it must yield each
        # turn's event immediately (re-yielded here right away) rather than
        # collecting them, since a turn's output only becomes durably
        # readable from session.state once the Runner processes the event
        # carrying its state_delta, and later turns inside the loop need to
        # read exactly that state. See discussion.py's own docstring.
        discussion_record: BoardroomDiscussion | None = None
        async for item in self.discussion.run(ctx, plan):
            if isinstance(item, Event):
                yield item
            else:
                discussion_record = item
        assert discussion_record is not None  # discussion.run() always yields exactly one at the end

        # The discussion record itself isn't an LlmAgent turn, so — same
        # rule as everywhere else in this file — it only persists to
        # session.state if it arrives via a state_delta on a yielded event.
        yield Event(
            author=self.name,
            branch=ctx.branch,
            actions=EventActions(
                state_delta={"boardroom_discussion": discussion_record.model_dump(mode="json")}
            ),
        )

        # Phase 5 — CEO synthesises whichever reports stand after phase 4.
        async for event in self.ceo.run_async(ctx):
            yield event

    def _read_plan(self, ctx: InvocationContext) -> BoardPlan:
        raw_plan = ctx.session.state.get(self.board_router.output_key)
        if raw_plan is None:
            raise PlannerError("board_router did not populate a BoardPlan in session state")
        try:
            return BoardPlan.model_validate(raw_plan)
        except ValidationError as exc:
            raise PlannerError(f"board_router produced an invalid BoardPlan: {exc}") from exc

    async def _run_branched(self, executive: LlmAgent, ctx: InvocationContext) -> list[Event]:
        """Run one executive on its own isolated branch, so ADK's
        branch-visibility rule hides its output from sibling executives
        while it still shares session.state and the phase-1/2 transcript
        with all of them. Mirrors the same technique ADK's own (deprecated)
        ParallelAgent uses internally."""
        branch_ctx = ctx.model_copy()
        suffix = f"{self.name}.{executive.name}"
        branch_ctx.branch = f"{ctx.branch}.{suffix}" if ctx.branch else suffix
        return [event async for event in executive.run_async(branch_ctx)]


def build_planner(settings: Settings = default_settings) -> PlannerAgent:
    """
    Construct and return the fully-wired Planner agent.

    Call once at startup and reuse across requests.
    """
    idea_validator = LlmAgent(
        name="idea_validator",
        model=settings.model,
        instruction=IDEA_VALIDATOR_PROMPT,
        output_key="enriched_idea",
    )

    board_router = LlmAgent(
        name="board_router",
        model=settings.model,
        instruction=BOARD_ROUTER_PROMPT,
        output_key="board_plan",
        output_schema=BoardPlan,
    )

    executives = {
        executive_cls.role: executive_cls().build(settings) for executive_cls in EXECUTIVE_REGISTRY
    }

    ceo = build_ceo_agent(settings)
    discussion = BoardroomDiscussionCoordinator(settings=settings)

    return PlannerAgent(
        idea_validator=idea_validator,
        board_router=board_router,
        executives=executives,
        discussion=discussion,
        ceo=ceo,
    )
