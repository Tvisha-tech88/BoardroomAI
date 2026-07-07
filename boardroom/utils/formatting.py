"""Helpers for converting Pydantic report models into display-ready strings."""

from boardroom.models.reports import BoardRecommendation, ExecutiveReport, Verdict

VERDICT_EMOJI = {
    Verdict.PROCEED: "✅",
    Verdict.CAUTION: "⚠️",
    Verdict.REJECT: "❌",
}

SCORE_BAR_LENGTH = 10


def score_bar(score: int) -> str:
    """'7/10' → '███████░░░ 7/10'"""
    filled = "█" * score
    empty = "░" * (SCORE_BAR_LENGTH - score)
    return f"{filled}{empty} {score}/10"


def format_executive_report(report: ExecutiveReport) -> str:
    """Single-agent report as a plain-text block (used in CLI / debug output)."""
    lines = [
        f"[{report.role}] {VERDICT_EMOJI[report.verdict]} {report.verdict.value}",
        f"Score: {score_bar(report.score)}",
        f"Headline: {report.headline}",
        "",
        "Strengths:",
        *[f"  + {s}" for s in report.strengths],
        "",
        "Concerns:",
        *[f"  - {c}" for c in report.concerns],
        "",
        f"Recommendation: {report.recommendation}",
    ]
    return "\n".join(lines)


def format_board_recommendation(rec: BoardRecommendation) -> str:
    """CEO synthesis as a plain-text block."""
    lines = [
        f"BOARD VERDICT: {rec.overall_verdict.value}  (confidence {rec.confidence}/10)",
        f"Board Score: {score_bar(int(rec.board_score))}",
        "",
        rec.executive_summary,
        "",
        "Consensus:",
        *[f"  ✓ {p}" for p in rec.consensus_points],
        "",
        "Dissent:",
        *[f"  ✗ {p}" for p in rec.dissent_points],
        "",
        f"Critical Risk:        {rec.critical_risk}",
        f"Critical Opportunity: {rec.critical_opportunity}",
        "",
        "Conditions:",
        *[f"  • {c}" for c in rec.conditions],
        "",
        "Next Steps:",
        *[f"  → {s}" for s in rec.next_steps],
    ]
    return "\n".join(lines)
