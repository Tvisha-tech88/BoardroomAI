"""
BaseExecutiveAgent — the execution engine every executive seat inherits.

Six executives (CTO, CFO, CMO, CPO, Legal, Risk) differ only in *what* they
evaluate — role, prompt, output schema, tools. They never differ in *how* a
turn against Gemini is executed. Every cross-cutting concern below is
therefore identical across all six and lives here exactly once:

  Gemini client / tool execution
      build() configures an ADK LlmAgent; _invoke_model() drives it through
      a disposable ADK Runner + session. We deliberately don't call the raw
      Gemini SDK or hand-roll a function-calling loop — ADK already owns a
      maintained implementation of tool execution and streaming, and this
      project already depends on google-adk (pyproject.toml). Reimplementing
      that here would duplicate framework code for no benefit.

  Retries
      tenacity.AsyncRetrying wraps a full turn (model call + parse), because
      a malformed JSON response is often just as fixable by asking again as
      a transient network error is. Each retry opens a brand-new ADK session
      (see _invoke_model) rather than continuing the old one, so a retry is
      a genuinely fresh attempt, not a continuation of a turn that already
      produced a bad answer.

  Logging
      One logger per role. A line on every attempt, every failure, and the
      final outcome (verdict, score, duration, attempt count).

  Structured output parsing
      Raw response text -> `output_model` (a Pydantic model; defaults to
      ExecutiveReport, but subclasses may declare a different schema).

  Error handling
      Two narrow exception types (ExecutiveExecutionError,
      ExecutiveOutputError) instead of letting ADK/JSON/Pydantic exceptions
      leak to callers. Both are retried; after `max_attempts` they propagate
      to the caller unchanged.

  Prompt construction
      _render_prompt() turns whatever context the caller passes (a Pydantic
      model, a dict, or a raw string) into the Gemini user turn. Subclasses
      never touch this — they only supply the static system_prompt.

  Execution timing
      Wall-clock duration is attached to every result and log line. This is
      also where `settings.timeout_seconds` — declared in config/settings.py
      since Phase 0 but never actually read anywhere — gets enforced.

Subclasses declare ONLY:
    role          - ExecutiveRole
    system_prompt - str
    output_model  - type[BaseModel]      (defaults to ExecutiveReport)
    tools         - Sequence[Any]        (defaults to no tools)

e.g.:

    class CTOAgent(BaseExecutiveAgent):
        role = ExecutiveRole.CTO
        system_prompt = CTO_PROMPT
        tools = (google_search,)

BaseExecutiveAgent is a plain class, not a @dataclass: it has no per-instance
fields to initialise beyond a logger derived from `role`. A dataclass's
auto-generated __init__/__eq__ would add machinery with nothing to do here.
ExecutiveExecutionResult below *is* worth modelling explicitly (as a Pydantic
model, matching the rest of boardroom.models) because it's a real value with
fields a caller needs to serialise and log.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import Mapping, Sequence
from typing import Any, ClassVar
from uuid import uuid4

from google.adk.agents import LlmAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from boardroom.config.settings import Settings
from boardroom.config.settings import settings as default_settings
from boardroom.models.reports import ExecutiveReport
from boardroom.models.roles import ExecutiveRole

# Whatever the caller hands the executive to evaluate — usually the
# EnrichedIdea, kept loose so tests and future callers can pass a plain dict.
ExecutionContext = BaseModel | Mapping[str, Any] | str

_MARKDOWN_FENCE_RE = re.compile(r"^```(?:json)?\s*\n(.*)\n```\s*$", re.DOTALL)


def _strip_markdown_fence(text: str) -> str:
    """Gemini sometimes wraps structured JSON output in a markdown code
    fence (```json ... ```) despite the prompt asking for a bare JSON
    object — the executive prompts (unlike the router's) rely on
    hand-written instructions rather than output_schema, so nothing
    forces raw JSON. Strip the fence if present; otherwise pass text
    through unchanged so already-bare JSON keeps working."""
    stripped = text.strip()
    match = _MARKDOWN_FENCE_RE.match(stripped)
    return match.group(1) if match else stripped


class ExecutiveAgentError(Exception):
    """Base class for every failure raised by BaseExecutiveAgent.run()."""


class ExecutiveExecutionError(ExecutiveAgentError):
    """The Gemini/ADK turn itself failed: transport, tool, or timeout."""


class ExecutiveOutputError(ExecutiveAgentError):
    """The model responded, but the response didn't match `output_model`."""


class ExecutiveExecutionResult(BaseModel):
    """A parsed report plus the execution metadata callers need for
    logging, latency budgets, and (later) CEO-side synthesis."""

    model_config = {"frozen": True}

    report: ExecutiveReport
    duration_seconds: float
    attempts: int


class BaseExecutiveAgent:
    """Base class for every executive seat on the board. See module
    docstring for the full division of responsibilities."""

    role: ClassVar[ExecutiveRole]
    system_prompt: ClassVar[str]
    output_model: ClassVar[type[BaseModel]] = ExecutiveReport
    tools: ClassVar[Sequence[Any]] = ()

    # Temporarily 1 (was 3) to conserve free-tier daily quota for today's
    # demo recording — a full 6-executive run at 3 attempts each can exceed
    # the 20/day cap on its own. Restore to 3 once billing is enabled.
    max_attempts: ClassVar[int] = 1

    _APP_NAME: ClassVar[str] = "boardroom_ai"
    _USER_ID: ClassVar[str] = "system"

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if not hasattr(cls, "role") or not hasattr(cls, "system_prompt"):
            raise TypeError(f"{cls.__name__} must define 'role' and 'system_prompt'")

    def __init__(self) -> None:
        self._logger = logging.getLogger(f"boardroom.executives.{self.role.value.lower()}")

    # -- naming ---------------------------------------------------------------

    @property
    def agent_name(self) -> str:
        return f"{self.role.name.lower()}_agent"

    @property
    def output_key(self) -> str:
        return f"report_{self.role.name.lower()}"

    # -- construction -----------------------------------------------------------

    def build(self, settings: Settings = default_settings) -> LlmAgent:
        """
        Construct the configured ADK LlmAgent (Gemini model + tools) for
        this executive.

        Exposed publicly — not just an internal of run() — because the ADK
        orchestration pipeline (planner.py's ParallelAgent) wires raw
        LlmAgents into a single shared ADK session across all six
        executives. run() below is the standalone path: one executive, its
        own session, our own retry/logging/timing wrapped around it. Both
        read from the same subclass-declared role/prompt/tools, so they
        can't drift apart.
        """
        return LlmAgent(
            name=self.agent_name,
            model=settings.model,
            instruction=self.system_prompt,
            tools=list(self.tools),
            output_key=self.output_key,
        )

    # -- execution ----------------------------------------------------------

    async def run(
        self,
        context: ExecutionContext,
        *,
        settings: Settings = default_settings,
    ) -> ExecutiveExecutionResult:
        """
        Run this executive against `context` end-to-end: prompt
        construction, the Gemini turn (including tool execution), retries,
        structured parsing, and timing.

        Raises ExecutiveExecutionError or ExecutiveOutputError if every
        attempt is exhausted.
        """
        start = time.perf_counter()
        attempts = 0

        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(self.max_attempts),
                wait=wait_exponential(multiplier=0.5, max=8),
                retry=retry_if_exception_type((ExecutiveExecutionError, ExecutiveOutputError)),
                reraise=True,
            ):
                with attempt:
                    attempts += 1
                    self._logger.info(
                        "%s turn %d/%d starting", self.role.value, attempts, self.max_attempts
                    )
                    raw_text = await self._invoke_model(context, settings)
                    report = self._parse_output(raw_text)
        except (ExecutiveExecutionError, ExecutiveOutputError):
            self._logger.error(
                "%s failed after %d attempt(s) in %.2fs",
                self.role.value,
                attempts,
                time.perf_counter() - start,
            )
            raise

        duration = time.perf_counter() - start
        self._logger.info(
            "%s completed in %.2fs after %d attempt(s) — confidence=%.2f risks=%d",
            self.role.value,
            duration,
            attempts,
            report.confidence_score,
            len(report.risks),
        )
        return ExecutiveExecutionResult(report=report, duration_seconds=duration, attempts=attempts)

    async def _invoke_model(self, context: ExecutionContext, settings: Settings) -> str:
        """
        Send one turn to Gemini via a disposable ADK Runner/session and
        return the agent's final response text.
        """
        agent = self.build(settings)
        session_service = InMemorySessionService()
        session_id = f"{self.output_key}-{uuid4()}"

        await session_service.create_session(
            app_name=self._APP_NAME, user_id=self._USER_ID, session_id=session_id
        )
        runner = Runner(app_name=self._APP_NAME, agent=agent, session_service=session_service)

        message = genai_types.Content(
            role="user",
            parts=[genai_types.Part.from_text(text=self._render_prompt(context))],
        )

        try:
            return await asyncio.wait_for(
                self._drain(runner, session_id, message),
                timeout=settings.timeout_seconds,
            )
        except TimeoutError as exc:
            raise ExecutiveExecutionError(
                f"{self.role.value} agent timed out after {settings.timeout_seconds}s"
            ) from exc
        except ExecutiveExecutionError:
            raise
        except Exception as exc:  # ADK/Gemini transport or tool-execution failure
            raise ExecutiveExecutionError(
                f"{self.role.value} agent turn raised {type(exc).__name__}: {exc}"
            ) from exc

    async def _drain(
        self, runner: Runner, session_id: str, message: genai_types.Content
    ) -> str:
        """Consume the event stream for one turn and return the final
        response text. Tool calls (e.g. google_search) happen inside this
        stream — ADK's Runner executes them, we just watch for the error
        signal and the final answer."""
        final_text: str | None = None

        async for event in runner.run_async(
            user_id=self._USER_ID, session_id=session_id, new_message=message
        ):
            if event.error_message:
                raise ExecutiveExecutionError(
                    f"{self.role.value} agent turn errored: {event.error_message}"
                )
            if event.is_final_response() and event.content and event.content.parts:
                final_text = "".join(part.text or "" for part in event.content.parts)

        if final_text is None:
            raise ExecutiveExecutionError(f"{self.role.value} agent produced no final response")
        return final_text

    @staticmethod
    def _render_prompt(context: ExecutionContext) -> str:
        """Turn whatever the caller passed into the user turn's text. This
        is the entirety of the 'prompt construction' responsibility —
        subclasses never override it, they only supply system_prompt."""
        if isinstance(context, BaseModel):
            return context.model_dump_json(indent=2)
        if isinstance(context, str):
            return context
        return json.dumps(dict(context), indent=2)

    def _parse_output(self, raw_text: str) -> ExecutiveReport:
        try:
            data = json.loads(_strip_markdown_fence(raw_text))
        except json.JSONDecodeError as exc:
            raise ExecutiveOutputError(
                f"{self.role.value} agent returned non-JSON output: {raw_text[:200]!r}"
            ) from exc

        try:
            return self.output_model.model_validate(data)
        except ValidationError as exc:
            raise ExecutiveOutputError(
                f"{self.role.value} agent output failed schema validation: {exc}"
            ) from exc

    def parse_report(self, raw_json: str) -> ExecutiveReport:
        """Public alias for _parse_output — parse a raw response outside of
        run(), e.g. when replaying a logged response in a test or notebook."""
        return self._parse_output(raw_json)
