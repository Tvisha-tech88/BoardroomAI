"""
Boardroom AI — Streamlit entry point.

Run with (from the project root — the project isn't pip-installed, so the
root must be on PYTHONPATH or `boardroom`/`frontend` won't resolve):

    PYTHONPATH=. streamlit run frontend/app.py

Scene state machine (st.session_state.stage):

    intro -> presenting -> meeting -> decision -> report

with an "error" branch off "meeting" for real runs only — the demo replay
below has no live pipeline behind it, so it can't fail the way a real
Gemini call can.

The "meeting" stage renders identically whether it's driven by a real
run_boardroom() pipeline or a paced replay of a canned demo BoardResult
(_replay_demo below) — same table, same log, same callback. The replay
exists so anyone without a configured GOOGLE_API_KEY (or judges who'd
rather not wait on live Gemini calls) still sees the full cinematic
meeting sequence, not a jump straight to the finished report. Every line
it narrates is real data pulled from the demo BoardResult (which
executives were actually convened, whether a discussion round actually
happened) — paced with time.sleep(), not fabricated content.
"""

from __future__ import annotations

import asyncio
import time

import streamlit as st

from boardroom.config.settings import settings
from boardroom.models.idea import IdeaSubmission
from boardroom.models.roles import ExecutiveRole
from boardroom.service import (
    BoardProgress,
    BoardResult,
    BoardroomError,
    MeetingPhase,
    run_boardroom,
)
from frontend.components.boardroom_scene import SeatState, default_seats, table_html
from frontend.components.ceo_moment import render_ceo_moment
from frontend.components.intro import render_enter_button_style, render_intro_scene
from frontend.components.meeting_log import render_meeting_log
from frontend.components.presentation_form import render_demo_action, render_presentation_form
from frontend.components.report import render_report
from frontend.demo_data import build_demo_result
from frontend.theme import inject_theme, render_html

st.set_page_config(
    page_title="Boardroom AI",
    page_icon="★",
    layout="centered",
    initial_sidebar_state="collapsed",
)

inject_theme()

# Every stage renders into this one placeholder rather than directly onto
# the page. Streamlit reconciles a rerun's element tree progressively, so
# without this, a slow stage (the meeting replay below runs several
# seconds of paced st.empty() updates via time.sleep()) would leave the
# *previous* stage's trailing elements (e.g. the presentation form) still
# visible underneath the new content until the whole script finishes —
# confirmed this actually happens by screenshotting mid-transition.
# Writing into a single st.empty() container instead replaces its entire
# contents the moment the new stage starts drawing, not at script end.
page = st.empty()

if "stage" not in st.session_state:
    st.session_state.stage = "intro"

_ROLE_LABELS = {
    ExecutiveRole.CTO: "Technology",
    ExecutiveRole.CFO: "Finance",
    ExecutiveRole.CMO: "Marketing",
    ExecutiveRole.CPO: "Product",
    ExecutiveRole.LEGAL: "Legal",
    ExecutiveRole.RISK: "Risk",
}


def _reset() -> None:
    for key in ("stage", "pending_idea", "result", "error_message", "demo_mode"):
        st.session_state.pop(key, None)


def _centered_button(label: str, **kwargs) -> bool:
    _left, mid, _right = st.columns([1, 1, 1])
    with mid:
        return st.button(label, use_container_width=True, **kwargs)


def _seats_from_progress(update: BoardProgress) -> list[SeatState]:
    required = [r.value for r in update.required_executives]
    completed = {r.value for r in update.completed_executives}
    seats = [
        SeatState(
            role="CEO",
            label="Chief Executive",
            status="active" if update.phase == MeetingPhase.SYNTHESIZING else "pending",
        )
    ]
    for role in required:
        if role in completed:
            status = "done"
        elif update.phase in (MeetingPhase.DELIBERATING, MeetingPhase.DISCUSSING):
            status = "active"
        else:
            status = "pending"
        seats.append(SeatState(role=role, label=_ROLE_LABELS[ExecutiveRole(role)], status=status))
    return seats


async def _drain(idea: IdeaSubmission, on_progress) -> BoardResult:
    result: BoardResult | None = None
    async for item in run_boardroom(idea, settings=settings):
        if isinstance(item, BoardProgress):
            on_progress(item)
        else:
            result = item
    if result is None:
        raise BoardroomError("The board concluded without producing a final recommendation.")
    return result


def _replay_demo(result: BoardResult, on_progress) -> None:
    required = tuple(result.plan.required_executives)
    on_progress(BoardProgress(phase=MeetingPhase.ENRICHING, detail="Reviewing the proposal."))
    time.sleep(0.5)
    on_progress(
        BoardProgress(
            phase=MeetingPhase.ROUTING,
            detail=f"Board convened for a {result.plan.category} idea — {len(required)} seat(s) called.",
            required_executives=required,
        )
    )
    time.sleep(0.6)
    completed: list[ExecutiveRole] = []
    for role in required:
        time.sleep(0.45)
        completed.append(role)
        on_progress(
            BoardProgress(
                phase=MeetingPhase.DELIBERATING,
                detail=f"{role.value} has reported in.",
                required_executives=required,
                completed_executives=tuple(completed),
            )
        )
    if result.discussion.rounds:
        time.sleep(0.5)
        on_progress(
            BoardProgress(
                phase=MeetingPhase.DISCUSSING,
                detail="The CEO raised a contradiction between reports — a revision round followed.",
                required_executives=required,
                completed_executives=tuple(completed),
            )
        )
    time.sleep(0.6)
    on_progress(
        BoardProgress(
            phase=MeetingPhase.SYNTHESIZING,
            detail="The CEO is weighing the board's verdict.",
            required_executives=required,
            completed_executives=tuple(completed),
        )
    )
    time.sleep(0.7)


def _run_meeting_stage() -> None:
    render_html(
        """
        <div class="brd-reveal" style="text-align:center; margin:0.5rem 0 1.8rem;">
            <div class="brd-eyebrow">Meeting in session</div>
            <div class="brd-section-title" style="font-size:1.8rem;">The board is deliberating</div>
        </div>
        """
    )
    table_slot = st.empty()
    log_slot = st.empty()
    log_lines: list[str] = []

    def _on_progress(update: BoardProgress) -> None:
        render_html(table_html(_seats_from_progress(update)), container=table_slot)
        log_lines.append(update.detail)
        render_meeting_log(log_lines, container=log_slot)

    if st.session_state.get("demo_mode"):
        _replay_demo(build_demo_result(), _on_progress)
        st.session_state.result = build_demo_result()
        st.session_state.stage = "decision"
        st.rerun()
        return

    try:
        result = asyncio.run(_drain(st.session_state.pending_idea, _on_progress))
    except BoardroomError as exc:
        st.session_state.stage = "error"
        st.session_state.error_message = str(exc)
        st.rerun()
    else:
        st.session_state.result = result
        st.session_state.stage = "decision"
        st.rerun()


with page.container():
    if st.session_state.stage == "intro":
        render_intro_scene()
        render_enter_button_style()
        if _centered_button("Enter the Boardroom"):
            st.session_state.stage = "presenting"
            st.rerun()

    elif st.session_state.stage == "presenting":
        render_html(table_html(default_seats(), staggered=True))
        render_html('<div class="brd-divider"></div>')
        idea = render_presentation_form()
        demo_clicked = render_demo_action()

        if idea is not None:
            st.session_state.stage = "meeting"
            st.session_state.pending_idea = idea
            st.session_state.demo_mode = False
            st.rerun()
        elif demo_clicked:
            st.session_state.stage = "meeting"
            st.session_state.demo_mode = True
            st.rerun()

    elif st.session_state.stage == "meeting":
        _run_meeting_stage()

    elif st.session_state.stage == "error":
        render_html(
            """
            <div class="brd-reveal" style="text-align:center; margin: 2rem 0 1rem;">
                <div class="brd-eyebrow">Something interrupted the session</div>
                <div class="brd-section-title" style="font-size:1.8rem;">The board could not be convened</div>
            </div>
            """
        )
        with st.container(border=True):
            st.error(st.session_state.get("error_message", "Unknown error."))
            render_html(
                "<div class='brd-faint' style='margin:0.6rem 0 1.2rem;'>This usually means GOOGLE_API_KEY is "
                "missing or invalid. You can still observe a completed session below.</div>"
            )
            col1, col2 = st.columns(2)
            with col1:
                if st.button("Try again", use_container_width=True):
                    _reset()
                    st.rerun()
            with col2:
                if st.button("Observe a completed session", type="secondary", use_container_width=True):
                    _reset()
                    st.session_state.stage = "decision"
                    st.session_state.result = build_demo_result()
                    st.rerun()

    elif st.session_state.stage == "decision":
        result: BoardResult = st.session_state.result
        dimmed_seats = [
            SeatState(role=r.value, label=_ROLE_LABELS[ExecutiveRole(r.value)], status="dimmed")
            for r in result.plan.required_executives
        ]
        render_html(table_html(dimmed_seats))
        verdict = result.recommendation.recommendation.verdict.value
        confidence_pct = round(result.recommendation.confidence * 100)
        render_ceo_moment(verdict, confidence_pct)

        if _centered_button("See the full report"):
            st.session_state.stage = "report"
            st.rerun()

    elif st.session_state.stage == "report":
        result: BoardResult = st.session_state.result
        render_report(result)
        render_html("<div style='height:1.2rem;'></div>")
        if _centered_button("Convene a new board"):
            _reset()
            st.rerun()
