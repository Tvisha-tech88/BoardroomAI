"""Streamlit component: downloadable meeting report.

The actual Markdown/PDF generation lives in boardroom.reporting — this
module only wires it up to st.download_button. Kept that way so the report
itself is testable and reusable without Streamlit (see tests/test_reporting.py).
"""

from __future__ import annotations

import streamlit as st

from boardroom.reporting import build_markdown_report, build_pdf_report
from boardroom.service import BoardResult
from frontend.theme import render_html


def render_download_section(result: BoardResult) -> None:
    render_html(
        """
        <div class="brd-reveal" style="text-align:center; margin: 0.5rem 0 1.2rem;">
            <div class="brd-eyebrow">Take it with you</div>
        </div>
        """
    )

    file_stem = result.idea.title.replace(" ", "_").lower()

    _left, mid, _right = st.columns([1, 2, 1])
    with mid:
        st.download_button(
            "Download Board Report",
            data=build_pdf_report(result),
            file_name=f"{file_stem}_board_report.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            "Markdown version",
            data=build_markdown_report(result),
            file_name=f"{file_stem}_board_report.md",
            mime="text/markdown",
            use_container_width=True,
            type="secondary",
        )
    with col2:
        st.download_button(
            "Raw data (JSON)",
            data=result.model_dump_json(indent=2),
            file_name=f"{file_stem}_board_data.json",
            mime="application/json",
            use_container_width=True,
            type="secondary",
        )
