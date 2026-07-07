"""
Declarative registry of every executive seat on the board.

To add an executive: create a new BaseExecutiveAgent subclass and append it
here. No other file — including planner.py — needs to change.
"""

from boardroom.agents.executives.base import BaseExecutiveAgent
from boardroom.agents.executives.cfo import CFOAgent
from boardroom.agents.executives.cmo import CMOAgent
from boardroom.agents.executives.cpo import CPOAgent
from boardroom.agents.executives.cto import CTOAgent
from boardroom.agents.executives.legal import LegalAgent
from boardroom.agents.executives.risk import RiskAgent

EXECUTIVE_REGISTRY: list[type[BaseExecutiveAgent]] = [
    CTOAgent,
    CFOAgent,
    CMOAgent,
    CPOAgent,
    LegalAgent,
    RiskAgent,
]
