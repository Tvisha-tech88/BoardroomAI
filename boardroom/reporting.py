"""
Board meeting report generation — Markdown and PDF, from a completed
BoardResult.

Kept out of frontend/ deliberately: turning a BoardResult into a document is
a data transformation, not a UI concern, so it's testable and reusable
without Streamlit (see tests/test_reporting.py) — the same reasoning that
already keeps boardroom.service separate from frontend/app.py.

Section mapping
------------------
The ten sections below are fixed. Which *executives* populate the four
domain-assessment sections varies with BoardPlan.required_executives — not
every idea convenes all six seats, and the ten section names don't map
one-to-one with the six possible executives:

  Cover Page            — idea title, category, overall verdict, prepared date
  Executive Summary     — BoardRecommendation.executive_summary
  Business Overview     — EnrichedIdea + BoardPlan — the idea itself and why
                          this board was composed this way, not any
                          executive's opinion of it
  Technical Assessment  — CTO
  Financial Assessment  — CFO
  Market Assessment     — CMO (market opportunity) *and* CPO (product
                          strategy). The brief names four domain sections,
                          not six, and product strategy has no better-fitting
                          named section — go-to-market and product-market fit
                          are conventionally discussed together in real board
                          materials, which is the same judgment call this
                          makes.
  Risk Assessment       — Risk (enterprise/strategic) *and* Legal
                          (regulatory), for the same reason, plus the CEO's
                          own key_risks as a distinct board-level synthesis —
                          not a copy of either executive's own risk list.
  Board Vote            — BoardRecommendation.board_vote + the derived
                          vote_tally
  Recommendation        — BoardRecommendation.recommendation (verdict +
                          rationale + conditions), confidence, and
                          critical_assumptions (what the recommendation
                          depends on, so it belongs with the decision it
                          supports, not buried earlier)
  Next Steps            — BoardRecommendation.action_plan

A domain section whose executive(s) weren't convened for this idea still
appears, saying so plainly, rather than silently vanishing — a report whose
structure changes shape per idea reads as broken, not as adaptive.
"""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from xml.sax.saxutils import escape as _esc

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, StyleSheet1, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from boardroom.models.reports import BoardRecommendation, ExecutiveReport, Risk, VoteStance
from boardroom.models.roles import ExecutiveRole
from boardroom.service import BoardResult

_NAVY = colors.HexColor("#161A2B")
_GOLD = colors.HexColor("#B8923A")
_GRAY = colors.HexColor("#5B6270")
_INK = colors.HexColor("#20232B")
_LIGHT = colors.HexColor("#F4F1EA")
_RULE = colors.HexColor("#D8D5CC")

_VERDICT_COLORS = {
    "FUND": colors.HexColor("#3C8F63"),
    "PILOT": colors.HexColor("#B8923A"),
    "REWORK": colors.HexColor("#C06A2C"),
    "REJECT": colors.HexColor("#B34848"),
}
_SEVERITY_COLORS = {
    "LOW": colors.HexColor("#3C8F63"),
    "MEDIUM": colors.HexColor("#B0A23A"),
    "HIGH": colors.HexColor("#C06A2C"),
    "CRITICAL": colors.HexColor("#B34848"),
}

_MARKET_ROLES: tuple[ExecutiveRole, ...] = (ExecutiveRole.CMO, ExecutiveRole.CPO)
_RISK_ROLES: tuple[ExecutiveRole, ...] = (ExecutiveRole.RISK, ExecutiveRole.LEGAL)


def _domain_reports(result: BoardResult, roles: tuple[ExecutiveRole, ...]) -> list[ExecutiveReport]:
    return [result.reports[role] for role in roles if role in result.reports]


def _generated_on() -> str:
    return datetime.now(UTC).strftime("%B %d, %Y")


# ── Markdown ──────────────────────────────────────────────────────────────────


def _markdown_domain_section(
    title: str,
    roles: tuple[ExecutiveRole, ...],
    result: BoardResult,
    *,
    extra_ceo_risks: list[Risk] | None = None,
) -> list[str]:
    lines = [f"## {title}", ""]
    reports = _domain_reports(result, roles)

    if not reports and not extra_ceo_risks:
        return [*lines, "_This domain was not part of this board's review._", "", "---", ""]

    for report in reports:
        lines += [
            f"### {report.executive_name.value} — {round(report.confidence_score * 100)}% confidence",
            "",
            report.summary,
            "",
            "**Findings**",
            *[f"- {f}" for f in report.findings],
            "",
            "**Recommendations**",
            *[f"- {r}" for r in report.recommendations],
        ]
        if report.risks:
            lines += ["", "**Risks**", *[f"- [{r.severity.value}] {r.description}" for r in report.risks]]
        lines.append("")

    if extra_ceo_risks:
        lines += [
            "### Board-Level Key Risks (CEO synthesis)",
            "",
            *[f"- [{r.severity.value}] {r.description}" for r in extra_ceo_risks],
            "",
        ]

    lines += ["---", ""]
    return lines


def build_markdown_report(result: BoardResult) -> str:
    """Render the full ten-section board meeting report as Markdown."""
    idea, plan, rec = result.idea, result.plan, result.recommendation
    tally = rec.vote_tally

    lines: list[str] = [
        f"# {idea.title}",
        "### Board Meeting Report",
        "",
        f"**Category:** {plan.category}  ",
        f"**Overall Verdict:** {rec.recommendation.verdict.value}  ",
        f"**Date Prepared:** {_generated_on()}  ",
        "**Prepared by:** Boardroom AI",
        "",
        "*Confidential — For Board Use Only*",
        "",
        "---",
        "",
        "## Executive Summary",
        "",
        rec.executive_summary,
        "",
        "---",
        "",
        "## Business Overview",
        "",
        f"**Value proposition:** {idea.value_proposition}",
        "",
        f"**Industry:** {idea.industry}  |  **Target market:** {idea.target_market}  |  **Stage:** {idea.stage}",
        "",
        idea.description,
        "",
        f"**Board composition rationale:** {plan.rationale}",
    ]
    if idea.ambiguities:
        lines += ["", "**Ambiguities flagged before review:**", *[f"- {a}" for a in idea.ambiguities]]
    lines += ["", "---", ""]

    lines += _markdown_domain_section("Technical Assessment", (ExecutiveRole.CTO,), result)
    lines += _markdown_domain_section("Financial Assessment", (ExecutiveRole.CFO,), result)
    lines += _markdown_domain_section("Market Assessment", _MARKET_ROLES, result)
    lines += _markdown_domain_section("Risk Assessment", _RISK_ROLES, result, extra_ceo_risks=rec.key_risks)

    lines += [
        "## Board Vote",
        "",
        f"**Tally:** {tally[VoteStance.SUPPORT]} Support · {tally[VoteStance.CAUTION]} Caution · "
        f"{tally[VoteStance.OPPOSE]} Oppose",
        "",
        "| Executive | Stance | Rationale |",
        "|---|---|---|",
        *[f"| {v.executive.value} | {v.stance.value} | {v.rationale} |" for v in rec.board_vote],
        "",
        "---",
        "",
        "## Recommendation",
        "",
        f"**Verdict:** {rec.recommendation.verdict.value}  |  **CEO Confidence:** {round(rec.confidence * 100)}%",
        "",
        rec.recommendation.rationale,
    ]
    if rec.recommendation.conditions:
        lines += ["", "**Conditions to proceed**", *[f"- {c}" for c in rec.recommendation.conditions]]
    lines += [
        "",
        "**Critical assumptions**",
        *[f"- {a}" for a in rec.critical_assumptions],
        "",
        "---",
        "",
        "## Next Steps",
        "",
        *[f"{i}. {s}" for i, s in enumerate(rec.action_plan, 1)],
    ]

    return "\n".join(lines)


# ── PDF ───────────────────────────────────────────────────────────────────────


def _build_styles() -> StyleSheet1:
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            "CoverEyebrow", fontName="Helvetica-Bold", fontSize=11, textColor=_GOLD,
            alignment=TA_CENTER, spaceAfter=8, tracking=1,
        )
    )
    styles.add(
        ParagraphStyle(
            "CoverTitle", fontName="Helvetica-Bold", fontSize=27, textColor=_NAVY,
            leading=32, alignment=TA_CENTER, spaceAfter=8,
        )
    )
    styles.add(
        ParagraphStyle(
            "CoverSubtitle", fontName="Helvetica", fontSize=13, textColor=_GRAY,
            alignment=TA_CENTER, spaceAfter=26,
        )
    )
    styles.add(
        ParagraphStyle(
            "CoverMeta", fontName="Helvetica", fontSize=9.5, textColor=_GRAY,
            alignment=TA_CENTER, spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            "SectionHeading", fontName="Helvetica-Bold", fontSize=15, textColor=_NAVY, spaceAfter=6
        )
    )
    styles.add(
        ParagraphStyle(
            "SubHeading", fontName="Helvetica-Bold", fontSize=11.5, textColor=_NAVY,
            spaceBefore=10, spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            "ReportBody", fontName="Helvetica", fontSize=10, textColor=_INK, leading=14, spaceAfter=8
        )
    )
    styles.add(ParagraphStyle("Meta", fontName="Helvetica-Bold", fontSize=8.5, textColor=_GRAY, spaceAfter=4))
    styles.add(
        ParagraphStyle(
            "BulletItem", fontName="Helvetica", fontSize=9.5, textColor=_INK, leading=13,
            leftIndent=12, spaceAfter=3,
        )
    )
    styles.add(ParagraphStyle("TableCell", fontName="Helvetica", fontSize=9, textColor=_INK, leading=12))
    return styles


def _footer(canvas, doc) -> None:  # noqa: ANN001
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(_GRAY)
    canvas.drawString(0.85 * inch, 0.55 * inch, "CONFIDENTIAL — For Board Use Only")
    canvas.drawRightString(LETTER[0] - 0.85 * inch, 0.55 * inch, f"Page {doc.page}")
    canvas.restoreState()


def _rule() -> HRFlowable:
    return HRFlowable(width="100%", thickness=1, color=_GOLD, spaceAfter=10)


def _cover_flowables(result: BoardResult, styles: StyleSheet1) -> list:
    idea, plan, rec = result.idea, result.plan, result.recommendation
    verdict = rec.recommendation.verdict.value
    verdict_color = _VERDICT_COLORS.get(verdict, _NAVY)

    badge = Table([[verdict]], colWidths=[2.3 * inch])
    badge.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 13),
                ("TEXTCOLOR", (0, 0), (-1, -1), verdict_color),
                ("BOX", (0, 0), (-1, -1), 1.1, verdict_color),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    centered_badge = Table([[badge]], colWidths=[6.3 * inch])
    centered_badge.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER")]))

    return [
        Spacer(1, 1.7 * inch),
        Paragraph("BOARD MEETING REPORT", styles["CoverEyebrow"]),
        Paragraph(_esc(idea.title), styles["CoverTitle"]),
        Paragraph(_esc(plan.category), styles["CoverSubtitle"]),
        centered_badge,
        Spacer(1, 0.7 * inch),
        Paragraph(f"Date Prepared: {_generated_on()}", styles["CoverMeta"]),
        Paragraph("Prepared by: Boardroom AI", styles["CoverMeta"]),
        Spacer(1, 1.3 * inch),
        Paragraph("CONFIDENTIAL — FOR BOARD USE ONLY", styles["CoverMeta"]),
    ]


def _simple_section(title: str, body_paragraphs: list, styles: StyleSheet1) -> list:
    return [Paragraph(title, styles["SectionHeading"]), _rule(), *body_paragraphs, Spacer(1, 14)]


def _business_overview_flowables(result: BoardResult, styles: StyleSheet1) -> list:
    idea, plan = result.idea, result.plan
    body = [
        Paragraph(f"<b>Value proposition:</b> {_esc(idea.value_proposition)}", styles["ReportBody"]),
        Paragraph(
            f"<b>Industry:</b> {_esc(idea.industry)}  |  <b>Target market:</b> {_esc(idea.target_market)}"
            f"  |  <b>Stage:</b> {_esc(idea.stage)}",
            styles["ReportBody"],
        ),
        Paragraph(_esc(idea.description), styles["ReportBody"]),
        Paragraph(f"<b>Board composition rationale:</b> {_esc(plan.rationale)}", styles["ReportBody"]),
    ]
    if idea.ambiguities:
        body.append(Paragraph("Ambiguities Flagged Before Review", styles["Meta"]))
        body += [Paragraph(f"• {_esc(a)}", styles["BulletItem"]) for a in idea.ambiguities]
    return _simple_section("Business Overview", body, styles)


def _domain_section_flowables(
    title: str,
    roles: tuple[ExecutiveRole, ...],
    result: BoardResult,
    styles: StyleSheet1,
    *,
    extra_ceo_risks: list[Risk] | None = None,
) -> list:
    reports = _domain_reports(result, roles)
    flow = [Paragraph(title, styles["SectionHeading"]), _rule()]

    if not reports and not extra_ceo_risks:
        flow.append(Paragraph("This domain was not part of this board's review.", styles["ReportBody"]))
        flow.append(Spacer(1, 14))
        return flow

    for report in reports:
        block = [
            Paragraph(
                f"{report.executive_name.value} — {round(report.confidence_score * 100)}% confidence",
                styles["SubHeading"],
            ),
            Paragraph(_esc(report.summary), styles["ReportBody"]),
            Paragraph("Findings", styles["Meta"]),
            *[Paragraph(f"• {_esc(f)}", styles["BulletItem"]) for f in report.findings],
            Paragraph("Recommendations", styles["Meta"]),
            *[Paragraph(f"• {_esc(r)}", styles["BulletItem"]) for r in report.recommendations],
        ]
        if report.risks:
            block.append(Paragraph("Risks", styles["Meta"]))
            block += [
                Paragraph(f"• [{r.severity.value}] {_esc(r.description)}", styles["BulletItem"])
                for r in report.risks
            ]
        flow.append(KeepTogether(block))
        flow.append(Spacer(1, 10))

    if extra_ceo_risks:
        ceo_block = [
            Paragraph("Board-Level Key Risks (CEO synthesis)", styles["SubHeading"]),
            *[
                Paragraph(f"• [{r.severity.value}] {_esc(r.description)}", styles["BulletItem"])
                for r in extra_ceo_risks
            ],
        ]
        flow.append(KeepTogether(ceo_block))

    flow.append(Spacer(1, 10))
    return flow


def _board_vote_flowables(rec: BoardRecommendation, styles: StyleSheet1) -> list:
    tally = rec.vote_tally
    data = [["Executive", "Stance", "Rationale"]]
    for vote in rec.board_vote:
        data.append([vote.executive.value, vote.stance.value, Paragraph(_esc(vote.rationale), styles["TableCell"])])

    table = Table(data, colWidths=[1.15 * inch, 1.0 * inch, 4.15 * inch], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), _NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.5, _RULE),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _LIGHT]),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    body = [
        Paragraph(
            f"Tally: {tally[VoteStance.SUPPORT]} Support &nbsp;·&nbsp; {tally[VoteStance.CAUTION]} Caution "
            f"&nbsp;·&nbsp; {tally[VoteStance.OPPOSE]} Oppose",
            styles["Meta"],
        ),
        Spacer(1, 6),
        table,
    ]
    return _simple_section("Board Vote", body, styles)


def _recommendation_flowables(rec: BoardRecommendation, styles: StyleSheet1) -> list:
    body = [
        Paragraph(
            f"<b>Verdict:</b> {rec.recommendation.verdict.value} &nbsp;|&nbsp; "
            f"<b>CEO Confidence:</b> {round(rec.confidence * 100)}%",
            styles["ReportBody"],
        ),
        Paragraph(_esc(rec.recommendation.rationale), styles["ReportBody"]),
    ]
    if rec.recommendation.conditions:
        body.append(Paragraph("Conditions to Proceed", styles["Meta"]))
        body += [Paragraph(f"• {_esc(c)}", styles["BulletItem"]) for c in rec.recommendation.conditions]
    body.append(Paragraph("Critical Assumptions", styles["Meta"]))
    body += [Paragraph(f"• {_esc(a)}", styles["BulletItem"]) for a in rec.critical_assumptions]
    return _simple_section("Recommendation", body, styles)


def _next_steps_flowables(rec: BoardRecommendation, styles: StyleSheet1) -> list:
    body = [Paragraph(f"{i}. {_esc(s)}", styles["BulletItem"]) for i, s in enumerate(rec.action_plan, 1)]
    return _simple_section("Next Steps", body, styles)


def build_pdf_report(result: BoardResult) -> bytes:
    """Render the full ten-section board meeting report as PDF bytes."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        topMargin=0.9 * inch,
        bottomMargin=0.9 * inch,
        leftMargin=0.85 * inch,
        rightMargin=0.85 * inch,
        title=f"{result.idea.title} — Board Meeting Report",
    )
    styles = _build_styles()
    rec = result.recommendation

    story: list = [*_cover_flowables(result, styles), PageBreak()]
    story += _simple_section(
        "Executive Summary", [Paragraph(_esc(rec.executive_summary), styles["ReportBody"])], styles
    )
    story += _business_overview_flowables(result, styles)
    story += _domain_section_flowables("Technical Assessment", (ExecutiveRole.CTO,), result, styles)
    story += _domain_section_flowables("Financial Assessment", (ExecutiveRole.CFO,), result, styles)
    story += _domain_section_flowables("Market Assessment", _MARKET_ROLES, result, styles)
    story += _domain_section_flowables(
        "Risk Assessment", _RISK_ROLES, result, styles, extra_ceo_risks=rec.key_risks
    )
    story += _board_vote_flowables(rec, styles)
    story += _recommendation_flowables(rec, styles)
    story += _next_steps_flowables(rec, styles)

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
