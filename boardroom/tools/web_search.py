"""
Web search tool wrapper.

ADK exposes google_search as a built-in tool. This module re-exports it with
a consistent import path and documents which agents use it.

Agents with enable_search=True: CTO, CMO, Legal
Agents without: CFO, CPO, Risk (their analysis is model-knowledge-driven)
"""

from google.adk.tools import google_search  # noqa: F401  (re-export)
