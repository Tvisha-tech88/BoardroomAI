"""The proposal form — floats as a glass panel over the boardroom scene.

Replaces the old idea_form.py entirely: different name, different framing
("Present Your Proposal" / "Convene the Board", not "submit a form"),
different visual treatment (glass, large serif heading, minimal labels).
"""

from __future__ import annotations

import streamlit as st

from boardroom.models.idea import IdeaSubmission
from frontend.theme import render_html


def render_presentation_form() -> IdeaSubmission | None:
    """Renders the proposal form. Returns an IdeaSubmission once the board
    is convened, else None (including on a validation failure)."""
    render_html(
        """
        <div class="brd-reveal" style="text-align:center; margin: 0.5rem 0 1.6rem;">
            <div class="brd-eyebrow">The floor is yours</div>
            <div class="brd-section-title" style="font-size:2rem;">Present Your Proposal</div>
            <div class="brd-section-sub">
                State your case plainly. The board will decide who among them needs to weigh in.
            </div>
        </div>
        """
    )

    with st.container(border=True):
        with st.form("presentation_form"):
            title = st.text_input("Name of the venture", placeholder="e.g. MedSync AI")
            description = st.text_area(
                "The proposal",
                placeholder="What does it do? Who is it for? What problem does it solve?",
                height=170,
            )

            col1, col2 = st.columns(2)
            with col1:
                industry = st.text_input("Industry", placeholder="e.g. HealthTech")
            with col2:
                target_market = st.text_input("Target market", placeholder="e.g. Hospital administrators")

            stage = st.selectbox("Current stage", options=["idea", "prototype", "mvp", "growth"], index=0)

            submitted = st.form_submit_button("Convene the Board", use_container_width=True)

        if submitted:
            if not title or not description:
                st.error("The board requires at least a name and a description before it will convene.")
                return None
            return IdeaSubmission(
                title=title,
                description=description,
                industry=industry or None,
                target_market=target_market or None,
                stage=stage,
            )

    return None


def render_demo_action() -> bool:
    """The quiet second door: see a completed session without presenting
    one yourself (no GOOGLE_API_KEY or wait required)."""
    render_html('<div class="brd-faint" style="text-align:center; margin: 1.1rem 0 0.6rem;">or</div>')
    _left, mid, _right = st.columns([1, 2, 1])
    with mid:
        return st.button("Observe a completed session", use_container_width=True, type="secondary")
