"""Legal seat on the board."""

from boardroom.agents.executives.base import BaseExecutiveAgent
from boardroom.config.prompts import LEGAL_PROMPT
from boardroom.models.roles import ExecutiveRole


class LegalAgent(BaseExecutiveAgent):
    role = ExecutiveRole.LEGAL
    system_prompt = LEGAL_PROMPT
    # google_search disabled: rejects with 401 ACCESS_TOKEN_TYPE_UNSUPPORTED on
    # this free-tier API key (grounding needs a billing-enabled project).
