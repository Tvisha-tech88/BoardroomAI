"""
The conference table: seven seats (CEO + six executives) arranged around a
virtual table, reused across three moments —

  1. The idle reveal right after "Enter the Boardroom" (every seat lights
     up in a staggered sequence, no real data yet — pure atmosphere).
  2. The live meeting (each seat's status is driven by real BoardProgress
     events from boardroom.service.run_boardroom — never a fake timer).
  3. The CEO moment (every seat but the CEO's dims).

A CSS grid with named areas (not absolute-percentage positioning) places
the seven seats — robust across the range of widths Streamlit's
block-container actually renders at, where hand-placed percentage
coordinates would drift. A soft radial "tabletop" glow sits beneath the
grid as one separate absolutely-positioned layer so the seats visually
read as gathered around something, not just scattered in a grid.
"""

from __future__ import annotations

from dataclasses import dataclass

from frontend.theme import BORDER, role_glyph

# grid-area names, matching the brief's layout:
#            CEO
#     CTO          CFO
#  Legal        Product
#      Marketing   Risk
_SEAT_ORDER = ["CEO", "CTO", "CFO", "Legal", "CPO", "CMO", "Risk"]
_GRID_AREA = {
    "CEO": "ceo",
    "CTO": "cto",
    "CFO": "cfo",
    "Legal": "legal",
    "CPO": "cpo",
    "CMO": "cmo",
    "Risk": "risk",
}


@dataclass(frozen=True)
class SeatState:
    role: str  # "CEO", "CTO", "CFO", "CMO", "CPO", "Legal", "Risk"
    label: str  # display name, e.g. "Chief Technology Officer"
    status: str = "pending"  # pending | active | done | dimmed
    note: str = ""  # e.g. "Analyzing…" or "84% confidence"


def _seat_html(seat: SeatState, *, stagger_index: int | None = None) -> str:
    modifier = f"brd-seat--{seat.status}" if seat.status != "pending" else ""
    delay_style = f' style="animation-delay:{stagger_index * 0.18:.2f}s"' if stagger_index is not None else ""
    reveal_class = "brd-reveal" if stagger_index is not None else ""
    note = seat.note or {"pending": "Awaiting session", "active": "In session", "done": "Reported"}.get(
        seat.status, ""
    )
    return f"""
    <div class="brd-seat {modifier} {reveal_class}" style="grid-area:{_GRID_AREA[seat.role]};"{delay_style}>
        <div class="brd-seat-portrait">{role_glyph(seat.role)}</div>
        <div class="brd-seat-name">{seat.label}</div>
        <div class="brd-seat-status">{note}</div>
    </div>
    """


def table_html(seats: list[SeatState], *, staggered: bool = False) -> str:
    seats_html = "".join(
        _seat_html(seat, stagger_index=i if staggered else None) for i, seat in enumerate(seats)
    )
    return f"""
    <div style="position:relative; padding: 2.5rem 1rem 1rem;">
        <div style="
            position:absolute; left:50%; top:52%; width:78%; height:60%;
            transform:translate(-50%,-50%);
            background: radial-gradient(ellipse at center, rgba(199,160,70,0.14), rgba(199,160,70,0.04) 55%, transparent 75%);
            border: 1px solid {BORDER};
            border-radius: 50%;
            filter: blur(2px);
            pointer-events: none;
        "></div>
        <div style="
            display:grid;
            grid-template-columns: repeat(5, 1fr);
            grid-template-rows: repeat(4, auto);
            grid-template-areas:
                '.     .    ceo   .     .'
                'cto   .    .     .     cfo'
                'legal .    .     .     cpo'
                '.     cmo  .     risk  .';
            row-gap: 2.1rem; column-gap: 0.5rem;
            position: relative;
        ">
            {seats_html}
        </div>
    </div>
    """


def default_seats(required_roles: list[str] | None = None) -> list[SeatState]:
    """The full roster, each pending — required_roles (if given) restricts
    to whichever executives BoardPlan actually convened for this idea; CEO
    always appears."""
    labels = {
        "CEO": "Chief Executive",
        "CTO": "Technology",
        "CFO": "Finance",
        "CMO": "Marketing",
        "CPO": "Product",
        "Legal": "Legal",
        "Risk": "Risk",
    }
    roles = ["CEO", *(required_roles or [r for r in _SEAT_ORDER if r != "CEO"])]
    return [SeatState(role=r, label=labels[r]) for r in _SEAT_ORDER if r in roles]
