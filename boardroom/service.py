"""
Boardroom orchestration service — the bridge between PlannerAgent (ADK) and
any caller (Streamlit, CLI, tests).

Two responsibilities live here, deliberately kept out of both PlannerAgent
(orchestration only) and the frontend (presentation only):

  1. Turning the raw ADK event stream into BoardProgress updates a UI can
     render *while the meeting is running* — which phase is active, and
     (during deliberation) which executives have reported so far.
  2. Turning the final session state into typed results (BoardResult) once
     the meeting concludes, so nothing downstream ever touches ADK session
     state directly.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from enum import Enum

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types
from pydantic import BaseModel, ConfigDict, Field

from boardroom.agents.planner import PlannerAgent, build_planner
from boardroom.config.settings import MissingApiKeyError, Settings, require_google_api_key
from boardroom.config.settings import settings as default_settings
from boardroom.models.discussion import BoardroomDiscussion
from boardroom.models.idea import EnrichedIdea, IdeaSubmission
from boardroom.models.plan import BoardPlan
from boardroom.models.reports import BoardRecommendation, ExecutiveReport
from boardroom.models.roles import ExecutiveRole

_APP_NAME = "boardroom_ai"
_USER_ID = "user"


class MeetingPhase(str, Enum):
    ENRICHING = "enriching"
    ROUTING = "routing"
    DELIBERATING = "deliberating"
    DISCUSSING = "discussing"
    SYNTHESIZING = "synthesizing"


class BoardProgress(BaseModel):
    """One incremental update, emitted while the board is in session."""

    model_config = ConfigDict(frozen=True)

    phase: MeetingPhase
    detail: str
    required_executives: tuple[ExecutiveRole, ...] = Field(default_factory=tuple)
    completed_executives: tuple[ExecutiveRole, ...] = Field(default_factory=tuple)


class BoardResult(BaseModel):
    """Everything a caller needs once the meeting has concluded."""

    model_config = ConfigDict(frozen=True)

    idea: EnrichedIdea
    plan: BoardPlan
    reports: dict[ExecutiveRole, ExecutiveReport]
    discussion: BoardroomDiscussion
    recommendation: BoardRecommendation


class BoardroomError(Exception):
    """The meeting could not be completed."""


async def run_boardroom(
    idea: IdeaSubmission,
    *,
    settings: Settings = default_settings,
    planner: PlannerAgent | None = None,
) -> AsyncIterator[BoardProgress | BoardResult]:
    """
    Run the full boardroom pipeline for one idea.

    Yields BoardProgress updates as the meeting proceeds, then a single
    final BoardResult. Callers that only want the end state can simply
    keep the last yielded item; callers rendering live progress (e.g. the
    Streamlit frontend) should render every BoardProgress as it arrives.

    `planner` is an injection seam for tests — real callers never pass it
    and get a freshly built one from `settings`. The API key check below
    only runs on that real path: a caller injecting a fake planner (every
    test in this project does) is deliberately not making real Gemini
    calls, so it shouldn't need a real key either.
    """
    if planner is None:
        try:
            require_google_api_key(settings)
        except MissingApiKeyError as exc:
            raise BoardroomError(str(exc)) from exc
        planner = build_planner(settings)
    session_service = InMemorySessionService()
    session_id = str(uuid.uuid4())

    await session_service.create_session(
        app_name=_APP_NAME, user_id=_USER_ID, session_id=session_id
    )
    runner = Runner(app_name=_APP_NAME, agent=planner, session_service=session_service)

    message = genai_types.Content(
        role="user", parts=[genai_types.Part.from_text(text=idea.model_dump_json())]
    )

    plan: BoardPlan | None = None
    completed: list[ExecutiveRole] = []
    announced_phases: set[str] = set()

    yield BoardProgress(phase=MeetingPhase.ENRICHING, detail="Reviewing your submission…")
    announced_phases.add("idea_validator")

    try:
        async for event in runner.run_async(
            user_id=_USER_ID, session_id=session_id, new_message=message
        ):
            if event.error_message:
                raise BoardroomError(event.error_message)

            author = event.author or ""

            if author == "board_router" and "board_router" not in announced_phases:
                announced_phases.add("board_router")
                yield BoardProgress(phase=MeetingPhase.ROUTING, detail="Assembling the board…")

            delta = event.actions.state_delta if event.actions else {}

            if author == "board_router" and "board_plan" in delta:
                plan = BoardPlan.model_validate(delta["board_plan"])
                yield BoardProgress(
                    phase=MeetingPhase.DELIBERATING,
                    detail=f"Board convened for a {plan.category} idea.",
                    required_executives=tuple(plan.required_executives),
                )

            for role in ExecutiveRole:
                report_key = f"report_{role.name.lower()}"
                if author == f"{role.name.lower()}_agent" and report_key in delta and role not in completed:
                    completed.append(role)
                    yield BoardProgress(
                        phase=MeetingPhase.DELIBERATING,
                        detail=f"{role.value} has reported in.",
                        required_executives=tuple(plan.required_executives) if plan else (),
                        completed_executives=tuple(completed),
                    )

            if author.startswith("ceo_discussion_round_") and author not in announced_phases:
                announced_phases.add(author)
                yield BoardProgress(
                    phase=MeetingPhase.DISCUSSING,
                    detail="The CEO is comparing reports for contradictions…",
                    required_executives=tuple(plan.required_executives) if plan else (),
                    completed_executives=tuple(completed),
                )

            for role in ExecutiveRole:
                report_key = f"report_{role.name.lower()}"
                is_revision = author.startswith(f"{role.name.lower()}_revision_round_")
                is_reevaluation = author.startswith(f"{role.name.lower()}_reevaluation_round_")
                if (is_revision or is_reevaluation) and report_key in delta:
                    verb = "revised" if is_revision else "re-evaluated"
                    yield BoardProgress(
                        phase=MeetingPhase.DISCUSSING,
                        detail=f"{role.value} {verb} their report.",
                        required_executives=tuple(plan.required_executives) if plan else (),
                        completed_executives=tuple(completed),
                    )

            if author == "ceo_agent" and "ceo_agent" not in announced_phases:
                announced_phases.add("ceo_agent")
                yield BoardProgress(
                    phase=MeetingPhase.SYNTHESIZING,
                    detail="The CEO is synthesising the board's verdict…",
                    required_executives=tuple(plan.required_executives) if plan else (),
                    completed_executives=tuple(completed),
                )
    except BoardroomError:
        raise
    except Exception as exc:  # ADK/Gemini transport failure
        raise BoardroomError(f"The board could not be convened: {exc}") from exc

    session = await session_service.get_session(
        app_name=_APP_NAME, user_id=_USER_ID, session_id=session_id
    )
    if session is None:
        raise BoardroomError("Session was lost before the meeting concluded.")
    state = session.state

    try:
        enriched_idea = EnrichedIdea.model_validate(state["enriched_idea"])
        board_plan = plan if plan is not None else BoardPlan.model_validate(state["board_plan"])
        reports = {
            role: ExecutiveReport.model_validate(state[f"report_{role.name.lower()}"])
            for role in board_plan.required_executives
        }
        discussion = BoardroomDiscussion.model_validate(state["boardroom_discussion"])
        recommendation = BoardRecommendation.model_validate(state["board_recommendation"])
    except KeyError as exc:
        raise BoardroomError(f"The board finished without producing {exc}.") from exc

    yield BoardResult(
        idea=enriched_idea,
        plan=board_plan,
        reports=reports,
        discussion=discussion,
        recommendation=recommendation,
    )
