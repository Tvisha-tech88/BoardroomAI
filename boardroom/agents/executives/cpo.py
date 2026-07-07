"""CPO seat on the board."""

from boardroom.agents.executives.base import BaseExecutiveAgent
from boardroom.config.prompts import CPO_PROMPT
from boardroom.models.roles import ExecutiveRole


class CPOAgent(BaseExecutiveAgent):
    role = ExecutiveRole.CPO
    system_prompt = CPO_PROMPT
    # no tools — analysis is model-knowledge-driven
