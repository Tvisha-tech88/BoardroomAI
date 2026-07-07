"""
CEO Agent — synthesises every convened executive's report into one
BoardRecommendation.

Has no tools and calls none: the CEO's mandate is synthesis of reports that
already exist, never independent research (see CEO_PROMPT's boundaries).

Receives its context the same way every agent after phase 1 does in
PlannerAgent: it runs on the unbranched invocation context, so per ADK's
branch-visibility rule it sees the enriched idea and every executive's
branch-tagged report — nothing needs to be manually injected.

output_schema=BoardRecommendation (not manual JSON parsing, unlike the
executives) mirrors board_router: ADK/Gemini enforce the structure natively,
and the validated result lands in session.state["board_recommendation"] as a
dict, ready for boardroom.service.run_boardroom to read. Without this, the
raw text response would sit in session state unparsed and
BoardRecommendation.model_validate(...) in service.py would fail against a
plain string.
"""

from google.adk.agents import LlmAgent

from boardroom.config.prompts import CEO_PROMPT
from boardroom.config.settings import Settings
from boardroom.config.settings import settings as default_settings
from boardroom.models.reports import BoardRecommendation


def build_ceo_agent(settings: Settings = default_settings) -> LlmAgent:
    return LlmAgent(
        name="ceo_agent",
        model=settings.model,
        instruction=CEO_PROMPT,
        output_key="board_recommendation",
        output_schema=BoardRecommendation,
    )
