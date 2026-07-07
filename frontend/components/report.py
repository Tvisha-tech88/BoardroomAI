"""
The board's final report — presented as a confidential document in nine
sections (styled tabs, not a stacked scroll of expanders), closing with a
CEO signature flourish and the download actions.

This is a presentation-layer regrouping of the same BoardResult data
boardroom.reporting already turns into the PDF/Markdown export. Legal gets
its own section here (the exported document pairs it with Risk) because
this screen's brief calls for "Legal Review" as its own thing — same
underlying data, a different reasonable layout for a different medium.
"""

from __future__ import annotations

import streamlit as st

from boardroom.models.reports import ExecutiveReport
from boardroom.models.roles import ExecutiveRole
from boardroom.service import BoardResult
from frontend.components.report_export import render_download_section
from frontend.theme import render_html, role_glyph, severity_color

_STANCE_COLORS = {"SUPPORT": "#4CAF7D", "CAUTION": "#C7A046", "OPPOSE": "#C15353"}


def _risk_items_html(risks) -> str:
    return "".join(
        f"""<li><span class="brd-badge" style="background:rgba(255,255,255,0.06);
            color:{severity_color(r.severity.value)}; border-color:{severity_color(r.severity.value)}66;">
            {r.severity.value}</span>&nbsp; {r.description}</li>"""
        for r in risks
    )


def _executive_block_html(report: ExecutiveReport) -> str:
    findings = "".join(f"<li>{f}</li>" for f in report.findings)
    recs = "".join(f"<li>{r}</li>" for r in report.recommendations)
    risks_block = (
        f"""<div class="brd-muted" style="margin-top:1.1rem; font-size:0.78rem;
            text-transform:uppercase; letter-spacing:0.08em;">Risks noted</div>
            <ul class="brd-doc-list">{_risk_items_html(report.risks)}</ul>"""
        if report.risks
        else ""
    )
    pct = round(report.confidence_score * 100)
    return f"""
    <div class="brd-reveal" style="margin-bottom:2rem;">
        <div style="display:flex; align-items:center; gap:0.85rem; margin-bottom:0.7rem;">
            <div class="brd-seat-portrait" style="width:2.7rem;height:2.7rem;font-size:1.15rem;">
                {role_glyph(report.executive_name.value)}
            </div>
            <div>
                <div style="font-weight:600;">{report.executive_name.value}</div>
                <div class="brd-faint">{pct}% confidence in this assessment</div>
            </div>
        </div>
        <p style="font-size:1.02rem; line-height:1.7;">{report.summary}</p>
        <div class="brd-muted" style="font-size:0.78rem; text-transform:uppercase; letter-spacing:0.08em;">
            Findings
        </div>
        <ul class="brd-doc-list">{findings}</ul>
        <div class="brd-muted" style="font-size:0.78rem; text-transform:uppercase; letter-spacing:0.08em; margin-top:1.1rem;">
            Recommendations
        </div>
        <ul class="brd-doc-list">{recs}</ul>
        {risks_block}
    </div>
    """


def _domain_section(result: BoardResult, roles: list[ExecutiveRole], label: str) -> None:
    present = [result.reports[r] for r in roles if r in result.reports]
    if not present:
        render_html(
            f'<div class="brd-muted brd-reveal" style="padding:2rem 0;">'
            f"The {label} was not part of this session&rsquo;s review.</div>"
        )
        return
    render_html("".join(_executive_block_html(r) for r in present))


def _board_vote_section(result: BoardResult) -> None:
    rec = result.recommendation
    rows = "".join(
        f"""
        <tr style="border-top:1px solid rgba(255,255,255,0.06);">
            <td style="padding:0.85rem 1rem 0.85rem 0; font-weight:600; white-space:nowrap;">{v.executive.value}</td>
            <td style="padding:0.85rem 1rem;">
                <span class="brd-badge" style="background:rgba(255,255,255,0.06);
                    color:{_STANCE_COLORS.get(v.stance.value, "#A5ADBA")};
                    border-color:{_STANCE_COLORS.get(v.stance.value, "#A5ADBA")}66;">
                    {v.stance.value}
                </span>
            </td>
            <td style="padding:0.85rem 0; color:#A5ADBA; font-size:0.92rem;">{v.rationale}</td>
        </tr>
        """
        for v in rec.board_vote
    )
    render_html(
        f"""
        <div class="brd-reveal">
            <div class="brd-faint" style="margin-bottom:1rem;">
                {_tally_summary(rec)}
            </div>
            <table style="width:100%; border-collapse:collapse;"><tbody>{rows}</tbody></table>
        </div>
        """
    )


def _tally_summary(rec) -> str:
    from boardroom.models.reports import VoteStance

    t = rec.vote_tally
    return (
        f"{t[VoteStance.SUPPORT]} Support &nbsp;·&nbsp; {t[VoteStance.CAUTION]} Caution "
        f"&nbsp;·&nbsp; {t[VoteStance.OPPOSE]} Oppose"
    )


def _recommendation_section(result: BoardResult) -> None:
    rec = result.recommendation
    conditions_block = (
        f"""<div class="brd-muted" style="font-size:0.78rem; text-transform:uppercase;
            letter-spacing:0.08em; margin-top:1.3rem;">Conditions to proceed</div>
            <ul class="brd-doc-list">{"".join(f"<li>{c}</li>" for c in rec.recommendation.conditions)}</ul>"""
        if rec.recommendation.conditions
        else ""
    )
    render_html(
        f"""
        <div class="brd-reveal">
            <p style="font-size:1.05rem; line-height:1.75;">{rec.recommendation.rationale}</p>
            {conditions_block}
            <div class="brd-muted" style="font-size:0.78rem; text-transform:uppercase; letter-spacing:0.08em; margin-top:1.3rem;">
                Critical assumptions
            </div>
            <ul class="brd-doc-list">{"".join(f"<li>{a}</li>" for a in rec.critical_assumptions)}</ul>
        </div>
        """
    )


def _next_steps_section(result: BoardResult) -> None:
    steps = "".join(f"<li>{s}</li>" for s in result.recommendation.action_plan)
    render_html(f'<div class="brd-reveal"><ol class="brd-doc-list">{steps}</ol></div>')


def _signature_html() -> str:
    return """
    <div class="brd-reveal" style="text-align:right; margin: 2.6rem 0 0.5rem; padding-right: 0.5rem;">
        <svg width="180" height="44" viewBox="0 0 180 44" style="display:inline-block;">
            <path d="M5 32 Q 28 6, 52 28 T 100 18 Q 126 4, 148 28 T 175 14"
                  fill="none" stroke="#C7A046" stroke-width="2" stroke-linecap="round"
                  style="stroke-dasharray:260; stroke-dashoffset:260; animation: brd-sign 1.8s ease forwards 0.2s;" />
        </svg>
        <div style="font-weight:600; margin-top:0.2rem;">Chief Executive Officer</div>
        <div class="brd-faint">Boardroom AI</div>
    </div>
    <style>@keyframes brd-sign { to { stroke-dashoffset: 0; } }</style>
    """


def render_report(result: BoardResult) -> None:
    render_html(
        """
        <div class="brd-reveal" style="text-align:center; margin: 0.5rem 0 1.6rem;">
            <div class="brd-eyebrow">Confidential — Board Use Only</div>
            <div class="brd-section-title" style="font-size:2.1rem;">The Board&rsquo;s Report</div>
        </div>
        """
    )

    with st.container(border=True):
        tabs = st.tabs(
            [
                "Executive Summary",
                "Technical",
                "Financial",
                "Market",
                "Legal",
                "Risk",
                "Board Vote",
                "Recommendation",
                "Next Steps",
            ]
        )
        with tabs[0]:
            render_html(
                f'<p class="brd-reveal" style="font-size:1.08rem; line-height:1.8;">'
                f"{result.recommendation.executive_summary}</p>"
            )
        with tabs[1]:
            _domain_section(result, [ExecutiveRole.CTO], "technical assessment")
        with tabs[2]:
            _domain_section(result, [ExecutiveRole.CFO], "financial assessment")
        with tabs[3]:
            _domain_section(result, [ExecutiveRole.CMO, ExecutiveRole.CPO], "market assessment")
        with tabs[4]:
            _domain_section(result, [ExecutiveRole.LEGAL], "legal review")
        with tabs[5]:
            _domain_section(result, [ExecutiveRole.RISK], "risk assessment")
            if result.recommendation.key_risks:
                render_html(
                    f"""
                    <div class="brd-muted" style="margin-top:1.2rem; font-size:0.78rem;
                        text-transform:uppercase; letter-spacing:0.08em;">
                        Board-level key risks (CEO synthesis)
                    </div>
                    <ul class="brd-doc-list">{_risk_items_html(result.recommendation.key_risks)}</ul>
                    """
                )
        with tabs[6]:
            _board_vote_section(result)
        with tabs[7]:
            _recommendation_section(result)
        with tabs[8]:
            _next_steps_section(result)

        render_html(_signature_html())

    render_html('<div class="brd-divider"></div>')
    render_download_section(result)
