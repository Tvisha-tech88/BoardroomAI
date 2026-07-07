"""CFO seat on the board."""

from boardroom.agents.executives.base import BaseExecutiveAgent
from boardroom.config.prompts import CFO_PROMPT
from boardroom.models.roles import ExecutiveRole


class CFOAgent(BaseExecutiveAgent):
    role = ExecutiveRole.CFO
    system_prompt = CFO_PROMPT
    # no tools — analysis is model-knowledge-driven
