"""
The CEO moment: every other seat dims, the CEO alone stays lit, then the
board's decision reveals. This is the dramatic hinge the whole session
builds toward — everything before it is deliberation, this is the verdict.
"""

from __future__ import annotations

from frontend.theme import ACCENT, render_html, verdict_color


def spotlight_html() -> str:
    return f"""
    <div class="brd-reveal" style="text-align:center; margin: 2.2rem 0 1rem;">
        <div style="
            width:118px; height:118px; border-radius:50%; margin:0 auto 1.1rem;
            display:flex; align-items:center; justify-content:center;
            font-family:'Fraunces',serif; font-size:2.4rem; font-weight:600;
            background: radial-gradient(circle at 35% 30%, rgba(255,255,255,0.10), #12141A);
            border: 1.5px solid {ACCENT};
            color: {ACCENT};
            box-shadow: 0 0 0 8px rgba(199,160,70,0.14), 0 0 70px 16px rgba(199,160,70,0.45);
            animation: brd-pulse 2.6s ease-in-out infinite;
        ">★</div>
        <div style="font-weight:600; font-size:1.05rem;">The Chief Executive</div>
        <div class="brd-muted" style="font-size:0.85rem;">has reached a decision</div>
    </div>
    """


def decision_reveal_html(verdict: str, confidence_pct: int) -> str:
    color = verdict_color(verdict)
    rule = f'<div style="color:{ACCENT}; letter-spacing:0.5em; font-size:0.8rem; opacity:0.7;">' + ("━" * 18) + "</div>"
    return f"""
    <div class="brd-reveal brd-glass" style="text-align:center; padding: 3rem 2rem; margin: 0.5rem 0 2rem;">
        {rule}
        <div class="brd-eyebrow" style="margin-top:1.3rem;">Board Decision</div>
        <div class="brd-display" style="font-size:clamp(2.2rem,6vw,3.4rem); color:{color}; margin: 0.5rem 0 1.4rem;">
            {verdict}
        </div>
        <div class="brd-muted" style="font-size:0.8rem; letter-spacing:0.08em; text-transform:uppercase;">Confidence</div>
        <div class="brd-display" style="font-size:2.1rem;">{confidence_pct}%</div>
        {rule}
    </div>
    """


def render_ceo_moment(verdict: str, confidence_pct: int, container=None) -> None:
    render_html(spotlight_html() + decision_reveal_html(verdict, confidence_pct), container=container)
