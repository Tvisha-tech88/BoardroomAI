"""Single source of truth for executive board roles.

Every place that needs to know "which executives exist" — the report
schema, the agent classes, the registry, the UI icons — reads from this
enum instead of restating role names as bare strings.
"""

from enum import Enum


class ExecutiveRole(str, Enum):
    CTO = "CTO"
    CFO = "CFO"
    CMO = "CMO"
    CPO = "CPO"
    LEGAL = "Legal"
    RISK = "Risk"
