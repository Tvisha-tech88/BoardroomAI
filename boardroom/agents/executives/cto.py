"""
CTO seat on the board.

Responsibility: technical feasibility only — architecture, scalability, AI
feasibility, recommended stack, infrastructure, engineering effort,
timeline, and technical risks. CTO_PROMPT explicitly excludes marketing and
finance; those belong to CMOAgent and CFOAgent respectively.

Usage:
    result = await CTOAgent().run(enriched_idea)  # ExecutiveExecutionResult
    report = result.report                        # ExecutiveReport
"""

from boardroom.agents.executives.base import BaseExecutiveAgent
from boardroom.config.prompts import CTO_PROMPT
from boardroom.models.roles import ExecutiveRole


class CTOAgent(BaseExecutiveAgent):
    role = ExecutiveRole.CTO
    system_prompt = CTO_PROMPT
    # google_search disabled: rejects with 401 ACCESS_TOKEN_TYPE_UNSUPPORTED on
    # this free-tier API key (grounding needs a billing-enabled project).
