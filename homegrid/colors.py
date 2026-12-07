"""Colori: contrasto secondo la formula WCAG e abbinamenti sul cerchio cromatico."""

from __future__ import annotations

import colorsys
import math
import re

MIN_CONTRAST = 4.5  # soglia fissata nei KPI del progetto
PALETTE_REACH = 60  # oltre questa differenza (ΔE) un colore non c'entra con la palette
PALETTE_LIMIT = 25  # entro questa differenza un mobile si considera "in palette"
_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def normalize(color: str) -> str:
    match = _HEX.match(color.strip()) if isinstance(color, str) else None
    if not match:
        raise ValueError(f"invalid colour: {color!r} (expected '#rrggbb')")
    return "#" + match.group(1).lower()


def _rgb(color: str) -> tuple[float, float, float]:
    value = normalize(color)[1:]
    return tuple(int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))


def luminance(color: str) -> float:
    """Luminanza relativa (WCAG 2.x)."""

    def linear(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(c) for c in _rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(first: str, second: str) -> float:
    """Rapporto di contrasto, da 1 (colori uguali) a 21 (nero su bianco)."""
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def text_color(background: str) -> str:
    """Nero o bianco, quello più leggibile sullo sfondo dato."""
    return max(("#000000", "#ffffff"), key=lambda c: contrast(c, background))


def _rotate_hue(color: str, degrees: float) -> str:
    h, l, s = colorsys.rgb_to_hls(*_rgb(color))
    rgb = colorsys.hls_to_rgb((h + degrees / 360) % 1, l, s)
    return "#" + "".join(f"{round(c * 255):02x}" for c in rgb)


def palette(base: str) -> dict:
    """Abbinamenti per rotazione della tinta. Sui grigi la tinta non cambia nulla."""
    return {
        "base": normalize(base),
        "complementary": [_rotate_hue(base, 180)],
        "analogous": [_rotate_hue(base, -30), _rotate_hue(base, 30)],
        "triadic": [_rotate_hue(base, 120), _rotate_hue(base, 240)],
    }


def harmony(first: str, second: str) -> float:
    """Punteggio 0..1 di quanto due colori stanno bene insieme (regola semplice)."""
    h1, l1, s1 = colorsys.rgb_to_hls(*_rgb(first))
    h2, l2, s2 = colorsys.rgb_to_hls(*_rgb(second))

    def neutral(l: float, s: float) -> bool:
        return s < 0.2 or l < 0.12 or l > 0.9

    if neutral(l1, s1) or neutral(l2, s2):
        return 0.8  # un neutro si abbina quasi con tutto
    distance = abs(h1 - h2) * 360
    distance = min(distance, 360 - distance)
    # tinte uguali, analoghe, triadiche o complementari
    return max(max(0.0, 1 - abs(distance - ideal) / 45) for ideal in (0, 30, 120, 180))


def _lab(color: str) -> tuple[float, float, float]:
    """Spazio CIELAB (bianco D65): le distanze somigliano a quelle percepite."""

    def linear(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(c) for c in _rgb(color))
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    fx, fy, fz = (v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116 for v in (x, y, z))
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def palette_distance(color: str, chosen: tuple[str, ...]) -> float:
    """Differenza (ΔE 1976) dal colore più vicino della palette."""
    lab = _lab(color)
    return min(math.dist(lab, _lab(other)) for other in chosen)
