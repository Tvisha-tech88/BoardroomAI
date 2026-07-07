"""
The animated meeting log — replaces a loading spinner with a narrated,
line-by-line account of what's actually happening.

Purely presentational: every line this renders is real text describing a
real event (see app.py, where BoardProgress events and the roster of
actually-convened executives become log lines). Nothing here is a canned
animation standing in for progress that hasn't happened — the "CEO
entered. CTO entered." beat from the brief is realized as one honest line
once BoardPlan.required_executives is actually known, not a fixed timer.

Only the newest line animates in (see theme.py's .brd-log-line:last-child
rule) — each Streamlit rerun re-renders the whole block from scratch, so
without that rule every line would re-play its fade-in on every update.
"""

from __future__ import annotations

from frontend.theme import render_html


def render_meeting_log(lines: list[str], container=None) -> None:
    if not lines:
        return
    items = "".join(f'<div class="brd-log-line">{line}</div>' for line in lines)
    render_html(
        f'<div class="brd-glass" style="padding:1.1rem 1.4rem; max-height:220px; overflow-y:auto;">{items}</div>',
        container=container,
    )
