"""
The cinematic opening scene: black screen -> title typewriter -> cursor ->
tagline -> slow zoom -> title dims -> "Enter the Boardroom" appears.

Built as a components.html() iframe with a fully CSS-driven timeline
(animation-delay chains, no JS setTimeout) — no scripting needed, nothing
to race against Streamlit's own script lifecycle.

The title reveal uses `clip-path: inset()` animated by percentage, not the
more obvious `width: 0ch -> Nch` + `steps()` typewriter. Tried that first:
`ch` is the width of the font's "0" glyph, and in a bold proportional serif
like Fraunces several of this title's actual capitals (B, O, A, R, D, M)
render wider than that — the reveal hit its Nch target and stopped while
still visually mid-word, never reaching "AI". clip-path's percentages are
relative to the box's own real rendered width, so it can't drift out of
sync with the font's actual metrics. The caret is a separate absolutely
positioned element whose `left` animates in lockstep (same duration/steps),
so it still visually tracks the reveal as if it were "typing" it.

The "Enter the Boardroom" button deliberately is NOT inside that iframe —
see theme.py's module docstring for why. It's a real st.button whose
fade-in is timed via CSS animation-delay to land exactly when the iframe's
sequence finishes, so the seam between "animated scene" and "real widget"
is invisible.
"""

from __future__ import annotations

import streamlit.components.v1 as components

from frontend.theme import render_html

TITLE = "BOARDROOM AI"
TAGLINE = "Before you build, face the board."

# Tuned so the button's fade-in (in render_enter_button) lines up with the
# end of this sequence. Keep the two in sync if you change this.
_TITLE_CHARS = len(TITLE)
_TYPE_START = 1.6
_TYPE_DURATION = 1.3
_CARET_END = _TYPE_START + _TYPE_DURATION + 2.4
_TAGLINE_START = _CARET_END + 0.3
_ZOOM_START = _TAGLINE_START + 1.4
_DIM_START = _ZOOM_START + 2.0
BUTTON_DELAY = _DIM_START + 0.9  # seconds — used by render_enter_button()


def render_intro_scene() -> None:
    """The autoplaying animated portion — title, tagline, ambient zoom."""
    html = f"""
    <html>
    <head>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=Inter:ital,wght@1,400&display=swap');
        html, body {{
            margin: 0; padding: 0; background: transparent;
            display: flex; align-items: center; justify-content: center;
            height: 100%; overflow: hidden;
        }}
        .scene {{
            width: 100%; text-align: center;
            transform: scale(1);
            animation: zoom 3s ease-out {_ZOOM_START}s forwards;
        }}
        @keyframes zoom {{ to {{ transform: scale(1.06); }} }}

        .title-wrap {{
            position: relative;
            display: inline-block;
            animation: dim 1.1s ease {_DIM_START}s forwards;
        }}
        .title {{
            font-family: 'Fraunces', serif;
            font-weight: 700;
            font-size: clamp(2.6rem, 8vw, 6.2rem);
            color: #FFFFFF;
            letter-spacing: -0.01em;
            display: inline-block;
            white-space: nowrap;
            clip-path: inset(0 100% 0 0);
            animation: reveal {_TYPE_DURATION}s steps({_TITLE_CHARS}, end) {_TYPE_START}s forwards;
        }}
        .caret {{
            position: absolute;
            top: 8%; bottom: 12%; left: 0;
            width: 0.07em;
            background: #C7A046;
            animation:
                caret-move {_TYPE_DURATION}s steps({_TITLE_CHARS}, end) {_TYPE_START}s forwards,
                caret-blink 0.75s step-end {_TYPE_START}s 6;
        }}
        @keyframes reveal {{ to {{ clip-path: inset(0 0% 0 0); }} }}
        @keyframes caret-move {{ to {{ left: 100%; }} }}
        @keyframes caret-blink {{ 0%, 100% {{ opacity: 0; }} 50% {{ opacity: 1; }} }}
        @keyframes dim {{ to {{ opacity: 0.18; transform: scale(0.95); }} }}

        .tagline {{
            margin-top: 1.4rem;
            font-family: 'Fraunces', serif;
            font-style: italic;
            font-weight: 400;
            font-size: clamp(1rem, 2.2vw, 1.35rem);
            color: #A5ADBA;
            opacity: 0;
            transform: translateY(10px);
            animation: fadeUp 1s ease {_TAGLINE_START}s forwards;
        }}
        @keyframes fadeUp {{ to {{ opacity: 1; transform: translateY(0); }} }}
    </style>
    </head>
    <body>
        <div class="scene">
            <div class="title-wrap">
                <div class="title">{TITLE}</div>
                <div class="caret"></div>
            </div>
            <div class="tagline">&ldquo;{TAGLINE}&rdquo;</div>
        </div>
    </body>
    </html>
    """
    components.html(html, height=340)


def render_enter_button_style() -> None:
    """Scoped CSS timing the real st.button's entrance. Safe to call only
    on the intro screen — at that point it's the only button on the page,
    so there's no risk of this delayed fade-in leaking onto buttons in a
    later scene (each stage transition is a fresh script rerun)."""
    render_html(
        f"""
        <style>
        div[data-testid="stButton"] {{
            display: flex; justify-content: center;
            opacity: 0;
            animation: brd-cta-in 1s ease {BUTTON_DELAY}s forwards;
        }}
        @keyframes brd-cta-in {{
            from {{ opacity: 0; transform: translateY(8px); }}
            to   {{ opacity: 1; transform: translateY(0); }}
        }}
        </style>
        """
    )
