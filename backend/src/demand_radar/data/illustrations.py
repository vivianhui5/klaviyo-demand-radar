"""Flat product illustrations for the simulated boutique.

Each simulated product names a garment shape and a color. ``draw`` turns that
into a small, self-contained SVG, so every demo product has an image that
matches its name without stock photos or licensing. The look is a fashion flat:
a 120x120 stone backdrop, a soft gradient on the fabric and hairline seams a
tone off the fabric color rather than dark outlines.
"""

from __future__ import annotations

from collections.abc import Callable
from html import escape

BACKDROP_TOP, BACKDROP_BOTTOM = "#f3efe9", "#e6e0d7"
GOLD = "#b89a5e"
LINING = "#f5f1ea"  # shirt and lining peeking out from under lapels
FABRIC = "url(#fabric)"  # the gradient each drawing defines in its <defs>


def _mix(hex_color: str, other: str, amount: float) -> str:
    """Blend ``amount`` (0..1) of ``other`` into ``hex_color``."""
    a = [int(hex_color[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b, strict=True))


def _is_dark(hex_color: str) -> bool:
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.299 * r + 0.587 * g + 0.114 * b < 110


class _Pen:
    """Collects SVG elements in one color family."""

    def __init__(self, color: str) -> None:
        self.fill = color
        # Seams: on dark fabric a lighter tone reads; on light fabric a darker one.
        self.line = _mix(color, "#ffffff", 0.22) if _is_dark(color) else _mix(color, "#1d1e20", 0.3)
        self.shade = _mix(color, "#1d1e20", 0.12)
        self.light = _mix(color, "#ffffff", 0.14)
        self.parts: list[str] = []

    @property
    def defs(self) -> str:
        """A top-lit gradient for the main fabric, so garments don't look flat."""
        top, bottom = _mix(self.fill, "#ffffff", 0.1), _mix(self.fill, "#1d1e20", 0.08)
        return (
            '<linearGradient id="fabric" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/>'
            "</linearGradient>"
        )

    def path(self, d: str, fill: str | None = None, width: float = 0.9) -> None:
        self.parts.append(
            f'<path d="{d}" fill="{fill or FABRIC}" stroke="{self.line}" '
            f'stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"/>'
        )

    def stroke(self, d: str, color: str | None = None, width: float = 0.7) -> None:
        self.parts.append(
            f'<path d="{d}" fill="none" stroke="{color or self.line}" '
            f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>'
        )

    def dot(self, x: float, y: float, r: float = 1.6, fill: str | None = None) -> None:
        self.parts.append(
            f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill or self.line}" '
            f'stroke="{self.line}" stroke-width="0.5"/>'
        )


# ---------- jackets ----------


def _jacket(p: _Pen, hem: float, double: bool = False) -> None:
    p.path(f"M40 27 Q29 31 26 45 L20 {hem - 8} L30 {hem - 6} L35 53 Z", p.shade)
    p.path(f"M80 27 Q91 31 94 45 L100 {hem - 8} L90 {hem - 6} L85 53 Z", p.shade)
    p.path(f"M40 27 L50 21 L60 35 L70 21 L80 27 L86 52 L88 {hem} L32 {hem} L34 52 Z")
    p.path("M50 21 L60 35 L70 21 Q60 25 50 21 Z", LINING, 1.2)
    p.path("M50 21 L45 36 L51 40 L57 60 L60 35 Z", p.light, 1.2)
    p.path("M70 21 L75 36 L69 40 L63 60 L60 35 Z", p.light, 1.2)
    p.stroke(f"M60 60 L60 {hem}")
    p.stroke("M38 76 L50 76")
    p.stroke("M70 76 L82 76")
    buttons = [(55, 66), (65, 66), (55, 77), (65, 77)] if double else [(60, 67), (60, 78)]
    for x, y in buttons:
        p.dot(x, y, 1.8, p.light)


def blazer(p: _Pen) -> None:
    _jacket(p, 96)


def double_blazer(p: _Pen) -> None:
    _jacket(p, 96, double=True)


def longline_blazer(p: _Pen) -> None:
    _jacket(p, 106)


def tweed_jacket(p: _Pen) -> None:
    p.path("M40 30 Q30 34 27 47 L22 80 L32 82 L36 54 Z", p.shade)
    p.path("M80 30 Q90 34 93 47 L98 80 L88 82 L84 54 Z", p.shade)
    p.path("M40 30 Q60 40 80 30 L85 54 L86 86 L34 86 L35 54 Z")
    trim = _mix(p.fill, "#2f2e33", 0.55)
    p.stroke("M40 30 Q60 40 80 30", trim, 2.4)
    p.stroke("M60 36 L60 86", trim, 2.4)
    p.stroke("M34 86 L86 86", trim, 2.4)
    for y in (50, 62, 74):
        p.dot(56, y, 1.7, GOLD)
        p.dot(64, y, 1.7, GOLD)
    for x, y in ((30, 52), (44, 66), (76, 58), (90, 70), (48, 80), (72, 78)):
        p.stroke(f"M{x} {y} l3 1", trim, 0.9)


# ---------- dresses ----------


def wrap_dress(p: _Pen) -> None:
    p.path("M44 22 L36 30 L41 40 L46 34 Z", p.shade)
    p.path("M76 22 L84 30 L79 40 L74 34 Z", p.shade)
    p.path("M44 22 L60 46 L76 22 L78 50 L42 50 Z")
    p.path("M42 50 L78 50 L90 106 L30 106 Z")
    p.stroke("M76 22 L50 72 L42 106")
    p.path("M42 49 L78 49 L78 54 L42 54 Z", p.shade, 1.2)
    p.path("M74 54 L80 70 L76 71 L71 56 Z", p.shade, 1.2)


def sheath_dress(p: _Pen) -> None:
    p.path(
        "M46 20 Q60 28 74 20 L79 25 L75 44 Q73 52 77 60 L80 104 L40 104 "
        "L43 60 Q47 52 45 44 L41 25 Z"
    )
    p.stroke("M45 44 Q60 48 75 44")
    p.stroke("M60 92 L60 104")


def shirt_dress(p: _Pen) -> None:
    p.path("M44 24 L33 32 L37 46 L45 40 Z", p.shade)
    p.path("M76 24 L87 32 L83 46 L75 40 Z", p.shade)
    p.path("M44 24 L52 20 L60 26 L68 20 L76 24 L77 54 L84 104 L36 104 L43 54 Z")
    p.path("M52 20 L60 26 L56 32 Z", p.light, 1.2)
    p.path("M68 20 L60 26 L64 32 Z", p.light, 1.2)
    p.stroke("M60 26 L60 104")
    for y in (36, 46, 66, 78, 90):
        p.dot(62.5, y, 1.3, LINING)
    p.path("M42 52 L78 52 L78 57 L42 57 Z", p.shade, 1.2)


def knit_dress(p: _Pen) -> None:
    p.path("M45 24 Q36 28 33 40 L28 84 L36 85 L41 46 Z", p.shade)
    p.path("M75 24 Q84 28 87 40 L92 84 L84 85 L79 46 Z", p.shade)
    p.path("M45 24 Q60 30 75 24 L78 52 L82 106 L38 106 L42 52 Z")
    p.stroke("M48 25 Q60 32 72 25")
    for x in (50, 56, 62, 68):
        p.stroke(f"M{x} 60 L{x + (x - 60) * 0.1} 104", p.shade, 0.9)


def pleated_dress(p: _Pen) -> None:
    p.path("M48 20 Q60 26 72 20 L76 24 L74 50 L46 50 L44 24 Z")
    p.path("M46 50 L74 50 L90 106 L30 106 Z")
    for x in (38, 46, 54, 62, 70, 78):
        p.stroke(f"M{50 + (x - 50) * 0.35} 52 L{x + 2} 106", p.shade, 1.0)
    p.path("M46 48 L74 48 L74 53 L46 53 Z", p.shade, 1.2)


# ---------- trousers and skirts ----------


def _trousers(p: _Pen, top: float, bottom: float, spread: float, pleats: bool = False) -> None:
    left, right = 60 - spread, 60 + spread
    p.path(
        f"M41 {top + 8} L79 {top + 8} L{right} {bottom} L63 {bottom} L60 54 "
        f"L57 {bottom} L{left} {bottom} Z"
    )
    p.path(f"M41 {top} L79 {top} L79 {top + 8} L41 {top + 8} Z", p.shade)
    p.stroke(f"M60 {top + 8} L60 40")
    if pleats:
        p.stroke(f"M50 {top + 8} L48 52", p.shade, 1.0)
        p.stroke(f"M70 {top + 8} L72 52", p.shade, 1.0)
    p.stroke(f"M48 {top + 8} Q47 {top + 16} 42 {top + 18}")
    p.stroke(f"M72 {top + 8} Q73 {top + 16} 78 {top + 18}")


def wide_leg(p: _Pen) -> None:
    _trousers(p, 16, 106, 28)


def cigarette(p: _Pen) -> None:
    _trousers(p, 16, 106, 16)


def pleated_trousers(p: _Pen) -> None:
    _trousers(p, 16, 106, 24, pleats=True)


def culottes(p: _Pen) -> None:
    _trousers(p, 24, 86, 32, pleats=True)


def pencil_skirt(p: _Pen) -> None:
    p.path("M42 30 L78 30 L80 40 L75 100 L45 100 L40 40 Z")
    p.path("M42 22 L78 22 L78 30 L42 30 Z", p.shade)
    p.stroke("M60 88 L60 100")
    p.stroke("M50 30 L50 44", p.shade, 1.0)
    p.stroke("M70 30 L70 44", p.shade, 1.0)


# ---------- tops ----------


def _sleeves(p: _Pen, length: float) -> None:
    p.path(f"M44 24 Q34 28 31 40 L25 {length} L34 {length + 2} L39 46 Z", p.shade)
    p.path(f"M76 24 Q86 28 89 40 L95 {length} L86 {length + 2} L81 46 Z", p.shade)


def shell(p: _Pen) -> None:
    p.path("M45 24 Q60 32 75 24 L84 31 L80 48 L83 92 L37 92 L40 48 L36 31 Z")
    p.stroke("M47 26 Q60 34 73 26", p.shade, 1.0)
    p.stroke("M40 48 Q60 52 80 48", p.light, 1.0)


def bow_blouse(p: _Pen) -> None:
    _sleeves(p, 86)
    p.path("M44 24 Q60 30 76 24 L80 50 L82 94 L38 94 L40 50 Z")
    p.path("M60 30 L48 24 L46 36 Z", p.light, 1.2)
    p.path("M60 30 L72 24 L74 36 Z", p.light, 1.2)
    p.path("M58 30 L52 52 L56 53 L60 34 L64 53 L68 52 L62 30 Z", p.light, 1.2)
    p.dot(60, 30, 2.4, p.shade)


def cardigan(p: _Pen) -> None:
    _sleeves(p, 88)
    p.path("M44 24 L60 58 L76 24 L80 50 L82 94 L38 94 L40 50 Z")
    p.path("M44 24 Q60 30 76 24 L60 58 Z", LINING, 1.2)
    p.stroke("M60 58 L60 94")
    for y in (64, 74, 84):
        p.dot(63, y, 1.5, p.light)
    p.path("M38 88 L82 88 L82 94 L38 94 Z", p.shade, 1.0)


def button_down(p: _Pen) -> None:
    _sleeves(p, 84)
    p.path("M44 24 L52 20 L60 26 L68 20 L76 24 L80 50 L82 96 L38 96 L40 50 Z")
    p.path("M52 20 L60 26 L55 33 Z", p.light, 1.2)
    p.path("M68 20 L60 26 L65 33 Z", p.light, 1.2)
    p.stroke("M60 26 L60 96")
    for y in (38, 52, 66, 80):
        p.dot(62.5, y, 1.3, p.shade)
    p.stroke("M44 46 L52 46 L52 56 L44 56 Z", p.shade, 1.0)


def mock_neck(p: _Pen) -> None:
    _sleeves(p, 88)
    p.path("M50 16 L70 16 L71 25 L49 25 Z", p.shade)
    p.path("M44 25 L76 25 L80 50 L81 94 L39 94 L40 50 Z")
    for x in (48, 54, 60, 66, 72):
        p.stroke(f"M{x} 30 L{x} 90", p.light, 0.8)


# ---------- accessories ----------


def tote(p: _Pen) -> None:
    p.stroke("M42 50 Q42 22 60 22 Q78 22 78 50", p.line, 3.2)
    p.path("M28 48 L92 48 L86 100 L34 100 Z")
    p.path("M28 48 L92 48 L91 56 L29 56 Z", p.shade, 1.2)
    p.dot(42, 52, 1.8, GOLD)
    p.dot(78, 52, 1.8, GOLD)
    p.stroke("M34 94 L86 94", p.light, 1.0)


def scarf(p: _Pen) -> None:
    p.path("M60 18 L100 58 L60 98 L20 58 Z")
    p.path("M60 26 L92 58 L60 90 L28 58 Z", p.light, 1.0)
    for x, y in ((60, 40), (44, 58), (76, 58), (60, 76), (60, 58)):
        p.dot(x, y, 3.0, LINING)
    p.stroke("M60 98 L54 110 M60 98 L60 112 M60 98 L66 110", p.line, 1.2)


def earrings(p: _Pen) -> None:
    for cx in (42, 78):
        p.stroke(f"M{cx} 44 L{cx} 58", GOLD, 2.0)
        p.parts.append(
            f'<circle cx="{cx}" cy="70" r="14" fill="{p.fill}" stroke="{GOLD}" stroke-width="2"/>'
            f'<circle cx="{cx - 4}" cy="65" r="4" fill="#ffffff" opacity="0.8"/>'
        )
        p.dot(cx, 42, 3.2, GOLD)


def flats(p: _Pen) -> None:
    for dx, dy in ((0, 0), (8, 22)):
        p.path(
            f"M{18 + dx} {62 + dy} Q{17 + dx} {50 + dy} {32 + dx} {48 + dy} L{62 + dx} {48 + dy} "
            f"Q{88 + dx} {50 + dy} {102 + dx} {60 + dy} Q{60 + dx} {68 + dy} {18 + dx} {62 + dy} Z"
        )
        p.path(
            f"M{28 + dx} {52 + dy} Q{44 + dx} {58 + dy} {60 + dx} {52 + dy}",
            LINING,
            1.0,
        )


SHAPES: dict[str, Callable[[_Pen], None]] = {
    f.__name__: f
    for f in (
        blazer,
        double_blazer,
        longline_blazer,
        tweed_jacket,
        wrap_dress,
        sheath_dress,
        shirt_dress,
        knit_dress,
        pleated_dress,
        wide_leg,
        cigarette,
        pleated_trousers,
        culottes,
        pencil_skirt,
        shell,
        bow_blouse,
        cardigan,
        button_down,
        mock_neck,
        tote,
        scarf,
        earrings,
        flats,
    )
}


def draw(shape: str, color: str, *, title: str = "") -> str:
    """A standalone SVG of ``shape`` in ``color``. Unknown shapes raise ``KeyError``."""
    pen = _Pen(color)
    SHAPES[shape](pen)
    label = f"<title>{escape(title)}</title>" if title else ""
    body = "".join(pen.parts)
    backdrop = (
        '<linearGradient id="backdrop" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{BACKDROP_TOP}"/>'
        f'<stop offset="1" stop-color="{BACKDROP_BOTTOM}"/></linearGradient>'
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" role="img">'
        f"{label}<defs>{backdrop}{pen.defs}</defs>"
        '<rect width="120" height="120" rx="16" fill="url(#backdrop)"/>'
        '<ellipse cx="60" cy="111" rx="36" ry="3.5" fill="#1d1e20" opacity="0.07"/>'
        f"{body}</svg>\n"
    )
