"""
Tests for executive agent construction and execution.

test_agent_construction / test_tools_wired_correctly / test_registry_* verify
agents are wired correctly with no LLM calls made (they only call .build()).

test_run_* drive BaseExecutiveAgent.run() end-to-end against a stub subclass
that fakes _invoke_model(), so retry/error/timing behaviour is verified
without touching the network or requiring GOOGLE_API_KEY.
"""

import pytest

from boardroom.agents.executives import (
    EXECUTIVE_REGISTRY,
    BaseExecutiveAgent,
    ExecutiveExecutionResult,
    ExecutiveOutputError,
)
from boardroom.config.settings import settings
from boardroom.models.roles import ExecutiveRole

# google_search is temporarily disabled on CTO/CMO/Legal: it rejects with
# 401 ACCESS_TOKEN_TYPE_UNSUPPORTED on a free-tier (non-billing-enabled) API
# key. Re-enable and flip these back to True once billing is set up.
EXPECTED_TOOLS = {
    ExecutiveRole.CTO: False,
    ExecutiveRole.CFO: False,
    ExecutiveRole.CMO: False,
    ExecutiveRole.CPO: False,
    ExecutiveRole.LEGAL: False,
    ExecutiveRole.RISK: False,
}

VALID_REPORT_JSON = """
{
  "executive_name": "CTO",
  "summary": "Technically straightforward to ship with commodity infrastructure.",
  "findings": ["The core ML component is a solved problem at this scale."],
  "recommendations": ["Build a thin vertical slice before committing to the full stack."],
  "confidence_score": 0.8,
  "next_actions": ["Spike the core prediction pipeline in a two-week sprint."]
}
"""


class _StubAgent(BaseExecutiveAgent):
    """A BaseExecutiveAgent subclass that fakes the Gemini/ADK turn so
    run()'s retry, parsing, and timing logic can be tested in isolation."""

    role = ExecutiveRole.CTO
    system_prompt = "irrelevant for this test"
    max_attempts = 3

    def __init__(self, responses: list[str]) -> None:
        super().__init__()
        self._responses = iter(responses)

    async def _invoke_model(self, context, settings):  # noqa: ARG002
        return next(self._responses)


@pytest.mark.parametrize("executive_cls", EXECUTIVE_REGISTRY)
def test_agent_construction(executive_cls):
    agent = executive_cls().build(settings)
    assert agent.name == f"{executive_cls.role.name.lower()}_agent"


def test_tools_wired_correctly():
    """CTO, CMO, and Legal should have google_search; CFO, CPO, Risk should not."""
    for executive_cls in EXECUTIVE_REGISTRY:
        agent = executive_cls().build(settings)
        assert (len(agent.tools) > 0) == EXPECTED_TOOLS[executive_cls.role]


def test_registry_covers_every_role():
    registered_roles = {executive_cls.role for executive_cls in EXECUTIVE_REGISTRY}
    assert registered_roles == set(ExecutiveRole)


def test_incomplete_subclass_raises():
    """Subclasses that forget 'role' or 'system_prompt' should fail fast."""
    with pytest.raises(TypeError):

        class IncompleteAgent(BaseExecutiveAgent):
            pass


async def test_run_succeeds_first_attempt():
    agent = _StubAgent(responses=[VALID_REPORT_JSON])
    result = await agent.run({"idea": "MedSync AI"})

    assert isinstance(result, ExecutiveExecutionResult)
    assert result.report.confidence_score == 0.8
    assert result.attempts == 1
    assert result.duration_seconds >= 0


async def test_run_retries_malformed_json_then_succeeds():
    agent = _StubAgent(responses=["not json at all", VALID_REPORT_JSON])
    result = await agent.run({"idea": "MedSync AI"})

    assert result.attempts == 2
    assert result.report.executive_name == ExecutiveRole.CTO


async def test_run_raises_after_exhausting_retries():
    agent = _StubAgent(responses=["bad", "still bad", "nope"])

    with pytest.raises(ExecutiveOutputError):
        await agent.run({"idea": "MedSync AI"})
