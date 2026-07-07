"""
Boardroom AI — cinematic design system.

This is a full replacement of the previous "corporate dashboard" visual
language, not a palette tweak. The brief: Apple keynote x Linear x Stripe x
Arc x Succession x a murder-mystery game's opening scene. Expensive,
minimal, mysterious, confident — never a chatbot, never an admin panel.

One rule still governs every component in this package (carried over
because it's a real, previously-hit bug, not a style preference): build any
element that holds only static content as ONE self-contained HTML string
passed to a single st.markdown(..., unsafe_allow_html=True) call. Streamlit
renders each call as its own DOM node — opening a tag in one call and
closing it in a later one does not nest real widgets placed in between, it
just produces broken HTML. Native interactive widgets (buttons, forms,
tabs) stay native, restyled via CSS below.

Two deliberate technical choices, both explained in full where they're used:
  - No Lottie. Every motion effect here (typewriter, glow, drift, signature
    draw) is CSS/JS, so there's no external asset that could fail to load
    or feel like stock motion graphics.
  - The intro's animated title lives inside an st.components.v1.html()
    iframe (real JS timing control); the "Enter the Boardroom" button that
    follows it is a real Streamlit button, not a click bridged out of the
    iframe. Bridging iframe clicks back to Streamlit's Python state needs
    either a full custom-component build or a postMessage/hidden-button
    hack — both are more fragile than they're worth for one button. CSS
    animation-delay times the real button's fade-in to land exactly when
    the iframe's sequence finishes, so it reads as one continuous scene.
"""

from __future__ import annotations

import streamlit as st

# ── Palette (exact values from the brief) ──────────────────────────────────────
BG = "#050608"
BG_SECONDARY = "#0D1117"
CARD = "rgba(255,255,255,0.05)"
CARD_SOLID = "#12141A"
TEXT = "#FFFFFF"
MUTED = "#A5ADBA"
FAINT = "#6B7180"
ACCENT = "#C7A046"
ACCENT_SOFT = "#E4C384"
BORDER = "rgba(255,255,255,0.08)"
BORDER_STRONG = "rgba(199,160,70,0.45)"

VERDICT_COLORS = {
    "FUND": "#4CAF7D",
    "PILOT": "#C7A046",
    "REWORK": "#C77A3C",
    "REJECT": "#C15353",
    "PROCEED": "#4CAF7D",
    "CAUTION": "#C7A046",
}

SEVERITY_COLORS = {
    "LOW": "#4CAF7D",
    "MEDIUM": "#C7B23C",
    "HIGH": "#C77A3C",
    "CRITICAL": "#C15353",
}

ROLE_GLYPHS = {
    "CEO": "★",
    "CTO": "⚙",
    "CFO": "$",
    "CMO": "◆",
    "CPO": "▣",
    "Legal": "⚖",
    "Risk": "▲",
}

# Fixed, hand-placed positions for the ambient dust-mote layer — not real
# randomness (Python doesn't need to re-roll these per rerun), just enough
# variety in position/size/duration to read as organic rather than a grid.
_PARTICLES = [
    (6, 12, 3, 22), (18, 78, 2, 26), (27, 34, 4, 19), (39, 90, 2, 24),
    (52, 8, 3, 28), (61, 55, 2, 21), (74, 25, 3, 25), (83, 70, 2, 23),
    (91, 42, 3, 27), (12, 60, 2, 20),
]


def verdict_color(value: str) -> str:
    return VERDICT_COLORS.get(value.upper(), ACCENT)


def severity_color(value: str) -> str:
    return SEVERITY_COLORS.get(value.upper(), MUTED)


def role_glyph(role: str) -> str:
    return ROLE_GLYPHS.get(role, "●")


def inject_theme() -> None:
    """Inject the full stylesheet. Call once, at the very top of app.py."""
    particles_css = "\n".join(
        f"""
        .brd-particle:nth-child({i + 1}) {{
            top: {top}%; left: {left}%;
            width: {size}px; height: {size}px;
            animation-duration: {dur}s;
            animation-delay: {-(i * 1.7):.1f}s;
        }}
        """
        for i, (top, left, size, dur) in enumerate(_PARTICLES)
    )

    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,400;9..144,500;9..144,600;9..144,700&family=Inter:wght@400;500;600;700&display=swap');

        html, body, .stApp {{
            background: {BG} !important;
        }}
        .stApp {{
            background:
                radial-gradient(ellipse 1000px 560px at 50% 10%, rgba(199,160,70,0.09), transparent 62%),
                radial-gradient(ellipse 1500px 1000px at 50% -5%, {BG_SECONDARY} 0%, {BG} 55%);
            color: {TEXT};
            font-family: 'Inter', -apple-system, sans-serif;
        }}
        .stApp::before {{
            content: "";
            position: fixed;
            inset: 0;
            pointer-events: none;
            z-index: 0;
            opacity: 0.05;
            mix-blend-mode: overlay;
            background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='120'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
        }}
        #MainMenu, footer, header {{ visibility: hidden; }}
        .block-container {{
            max-width: 1100px;
            padding-top: 2rem;
            padding-bottom: 4rem;
            position: relative;
            z-index: 1;
        }}

        /* ── Ambient floating particles — injected once via render_atmosphere() ── */
        .brd-particles {{
            position: fixed; inset: 0; overflow: hidden;
            pointer-events: none; z-index: 0;
        }}
        .brd-particle {{
            position: absolute;
            border-radius: 50%;
            background: radial-gradient(circle, rgba(199,160,70,0.55), transparent 70%);
            filter: blur(1px);
            animation-name: brd-drift;
            animation-iteration-count: infinite;
            animation-timing-function: ease-in-out;
        }}
        @keyframes brd-drift {{
            0%   {{ transform: translate(0,0); opacity: 0.15; }}
            50%  {{ transform: translate(12px,-22px); opacity: 0.55; }}
            100% {{ transform: translate(0,0); opacity: 0.15; }}
        }}
        {particles_css}

        /* ── Typography ── */
        .brd-display {{
            font-family: 'Fraunces', serif;
            font-weight: 600;
            letter-spacing: -0.01em;
            color: {TEXT};
            line-height: 1.05;
        }}
        .brd-tagline {{
            font-family: 'Fraunces', serif;
            font-style: italic;
            font-weight: 400;
            color: {MUTED};
        }}
        .brd-eyebrow {{
            text-transform: uppercase;
            letter-spacing: 0.32em;
            font-size: 0.7rem;
            color: {ACCENT};
            font-weight: 600;
        }}
        .brd-section-title {{
            font-family: 'Fraunces', serif;
            font-size: 1.6rem;
            font-weight: 600;
            color: {TEXT};
            margin: 0.2rem 0 0.2rem 0;
        }}
        .brd-section-sub {{ color: {MUTED}; font-size: 0.92rem; margin-bottom: 1.2rem; }}
        .brd-muted {{ color: {MUTED}; }}
        .brd-faint {{ color: {FAINT}; font-size: 0.8rem; }}

        .brd-divider {{
            height: 1px;
            background: linear-gradient(90deg, transparent, {BORDER_STRONG} 50%, transparent);
            margin: 2.2rem 0;
            border: none;
        }}

        /* ── Glass surfaces ── */
        .brd-glass {{
            background: {CARD};
            border: 1px solid {BORDER};
            border-radius: 20px;
            backdrop-filter: blur(20px);
            -webkit-backdrop-filter: blur(20px);
            box-shadow: 0 24px 70px -24px rgba(0,0,0,0.75);
        }}
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            background: {CARD};
            border: 1px solid {BORDER} !important;
            border-radius: 20px;
            backdrop-filter: blur(20px);
            box-shadow: 0 24px 70px -24px rgba(0,0,0,0.75);
        }}

        /* ── Buttons ── */
        .stButton>button, .stFormSubmitButton>button {{
            background: linear-gradient(180deg, {ACCENT_SOFT}, {ACCENT});
            color: #14110A;
            border: none;
            border-radius: 999px;
            font-weight: 600;
            font-size: 0.95rem;
            letter-spacing: 0.03em;
            padding: 0.7rem 2.1rem;
            box-shadow: 0 8px 30px -10px rgba(199,160,70,0.5);
            transition: transform 0.18s ease, box-shadow 0.18s ease;
        }}
        .stButton>button:hover, .stFormSubmitButton>button:hover {{
            transform: translateY(-2px);
            box-shadow: 0 14px 40px -12px rgba(199,160,70,0.7);
            color: #14110A;
        }}
        .stButton>button[kind="secondary"], .stFormSubmitButton>button[kind="secondary"] {{
            background: transparent;
            color: {TEXT};
            border: 1px solid {BORDER_STRONG};
            box-shadow: none;
        }}
        .stButton>button[kind="secondary"]:hover, .stFormSubmitButton>button[kind="secondary"]:hover {{
            border-color: {ACCENT};
            box-shadow: 0 8px 24px -12px rgba(199,160,70,0.4);
        }}
        .stDownloadButton>button {{
            background: transparent;
            border: 1px solid {BORDER_STRONG};
            color: {TEXT};
            border-radius: 999px;
            font-weight: 500;
        }}

        /* ── Form fields ── */
        .stTextInput input, .stTextArea textarea, .stSelectbox div[data-baseweb="select"] > div {{
            background: rgba(255,255,255,0.04) !important;
            color: {TEXT} !important;
            border-radius: 12px !important;
            border: 1px solid {BORDER} !important;
            font-family: 'Inter', sans-serif;
        }}
        .stTextInput input:focus, .stTextArea textarea:focus {{
            border-color: {ACCENT} !important;
            box-shadow: 0 0 0 1px {ACCENT}55 !important;
        }}
        label, .stTextInput label, .stTextArea label, .stSelectbox label {{
            color: {MUTED} !important;
            font-size: 0.82rem !important;
            letter-spacing: 0.02em;
        }}

        /* ── Tabs (used for the report's sections) ── */
        .stTabs [data-baseweb="tab-list"] {{ gap: 1.6rem; border-bottom: 1px solid {BORDER}; }}
        .stTabs [data-baseweb="tab"] {{
            color: {MUTED};
            font-family: 'Inter', sans-serif;
            font-weight: 500;
            padding-bottom: 0.8rem;
        }}
        .stTabs [aria-selected="true"] {{
            color: {TEXT} !important;
            border-bottom: 2px solid {ACCENT} !important;
        }}

        .stProgress > div > div > div {{ background-image: linear-gradient(90deg, {ACCENT}, {ACCENT_SOFT}); }}

        /* ── Small reusable primitives ── */
        .brd-badge {{
            display: inline-flex; align-items: center; gap: 0.4rem;
            padding: 0.3rem 0.85rem; border-radius: 999px;
            font-size: 0.76rem; font-weight: 600; letter-spacing: 0.04em;
            border: 1px solid transparent;
        }}
        .brd-meter-track {{ width: 100%; height: 6px; border-radius: 999px; background: rgba(255,255,255,0.08); overflow: hidden; }}
        .brd-meter-fill {{ height: 100%; border-radius: 999px; }}

        /* ── Seat component (boardroom_scene.py) ── */
        .brd-seat {{
            display: flex; flex-direction: column; align-items: center; gap: 0.5rem;
            transition: opacity 0.6s ease, filter 0.6s ease;
        }}
        .brd-seat-portrait {{
            width: 64px; height: 64px; border-radius: 50%;
            display: flex; align-items: center; justify-content: center;
            font-family: 'Fraunces', serif; font-size: 1.3rem; font-weight: 600;
            background: radial-gradient(circle at 35% 30%, rgba(255,255,255,0.08), {CARD_SOLID});
            border: 1.5px solid {BORDER};
            color: {FAINT};
            transition: all 0.6s ease;
        }}
        .brd-seat--active .brd-seat-portrait {{
            border-color: {ACCENT};
            color: {ACCENT};
            box-shadow: 0 0 0 4px rgba(199,160,70,0.12), 0 0 34px 6px rgba(199,160,70,0.35);
            animation: brd-pulse 1.8s ease-in-out infinite;
        }}
        .brd-seat--done .brd-seat-portrait {{
            border-color: {ACCENT_SOFT}; color: {ACCENT_SOFT};
            box-shadow: 0 0 22px 2px rgba(199,160,70,0.2);
        }}
        .brd-seat--dimmed {{ opacity: 0.25; filter: grayscale(0.6); }}
        @keyframes brd-pulse {{
            0%, 100% {{ box-shadow: 0 0 0 4px rgba(199,160,70,0.12), 0 0 34px 6px rgba(199,160,70,0.35); }}
            50%      {{ box-shadow: 0 0 0 7px rgba(199,160,70,0.18), 0 0 46px 10px rgba(199,160,70,0.5); }}
        }}
        .brd-seat-name {{ font-size: 0.85rem; font-weight: 600; color: {TEXT}; }}
        .brd-seat-status {{ font-size: 0.72rem; color: {MUTED}; letter-spacing: 0.02em; }}

        /* ── Meeting log — only the newest line animates in, see meeting_log.py ── */
        .brd-log-line {{
            font-size: 0.92rem; color: {MUTED}; padding: 0.15rem 0;
            font-family: 'Inter', sans-serif;
        }}
        .brd-log-line b {{ color: {TEXT}; }}
        .brd-log-line:last-child {{ animation: brd-log-in 0.5s ease both; color: {TEXT}; }}
        @keyframes brd-log-in {{
            from {{ opacity: 0; transform: translateY(6px); }}
            to   {{ opacity: 1; transform: translateY(0); }}
        }}

        /* ── Generic reveal / stagger utilities ── */
        .brd-reveal {{ animation: brd-fade-up 0.7s ease both; }}
        @keyframes brd-fade-up {{
            from {{ opacity: 0; transform: translateY(14px); }}
            to   {{ opacity: 1; transform: translateY(0); }}
        }}
        .brd-hover-lift {{ transition: transform 0.25s ease, box-shadow 0.25s ease; }}
        .brd-hover-lift:hover {{ transform: translateY(-3px); }}

        /* ── Report document lists (report.py) ── */
        .brd-doc-list {{ list-style: none; margin: 0.4rem 0 0; padding: 0; }}
        .brd-doc-list li {{
            position: relative; padding-left: 1.2rem; margin-bottom: 0.55rem;
            font-size: 0.95rem; line-height: 1.55; color: {TEXT};
        }}
        .brd-doc-list li::before {{
            content: "—"; position: absolute; left: 0; color: {ACCENT};
        }}
        ol.brd-doc-list {{ counter-reset: step; }}
        ol.brd-doc-list li::before {{
            counter-increment: step; content: counter(step) ".";
            font-weight: 600;
        }}
        </style>
        <div class="brd-particles">
        {"".join('<div class="brd-particle"></div>' for _ in _PARTICLES)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_html(html: str, container=None) -> None:
    """
    Render a raw HTML block.

    Strips leading whitespace from every line before handing it to
    st.markdown. Without this, HTML built by nested/indented Python
    f-strings keeps its source indentation, and any line landing 4+ spaces
    deep trips Streamlit's Markdown parser's indented-code-block rule — it
    gets escaped and displayed as literal text instead of rendered,
    unsafe_allow_html=True notwithstanding (hit this for real earlier in
    this project; it's not a hypothetical). Leading whitespace carries no
    visual meaning in HTML/CSS, so stripping it is always safe.
    """
    target = container if container is not None else st
    cleaned = "\n".join(line.strip() for line in html.strip().splitlines())
    target.markdown(cleaned, unsafe_allow_html=True)


def section_header(eyebrow: str, title: str, subtitle: str | None = None) -> None:
    """Consistent section heading used above every report section."""
    subtitle_html = f'<div class="brd-section-sub">{subtitle}</div>' if subtitle else ""
    render_html(
        f"""
        <div class="brd-reveal">
            <div class="brd-eyebrow">{eyebrow}</div>
            <div class="brd-section-title">{title}</div>
            {subtitle_html}
        </div>
        """
    )
