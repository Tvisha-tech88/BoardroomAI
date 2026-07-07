"""Risk seat on the board."""

from boardroom.agents.executives.base import BaseExecutiveAgent
from boardroom.config.prompts import RISK_PROMPT
from boardroom.models.roles import ExecutiveRole


class RiskAgent(BaseExecutiveAgent):
    role = ExecutiveRole.RISK
    system_prompt = RISK_PROMPT
    # no tools — analysis is model-knowledge-driven
