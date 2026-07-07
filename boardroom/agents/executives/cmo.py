"""CMO seat on the board."""

from boardroom.agents.executives.base import BaseExecutiveAgent
from boardroom.config.prompts import CMO_PROMPT
from boardroom.models.roles import ExecutiveRole


class CMOAgent(BaseExecutiveAgent):
    role = ExecutiveRole.CMO
    system_prompt = CMO_PROMPT
    # google_search disabled: rejects with 401 ACCESS_TOKEN_TYPE_UNSUPPORTED on
    # this free-tier API key (grounding needs a billing-enabled project).
