"""Theme tokens editable in admin: allow-listed names, strict colors, contrast.

Only ``#RRGGBB`` values are accepted, so a theme can never inject CSS.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

# Tarum indigo with turmeric, guava and leaf accents (IMPLEMENTATION_PLAN.md, section 5).
# The accents are backgrounds only: text on them is always the foreground colour.
DEFAULT_TOKENS: Final[dict[str, str]] = {
    "background": "#F6F5FE",
    "surface": "#FFFFFF",
    "foreground": "#17153B",
    "muted": "#56547C",
    "primary": "#2F2DAA",
    "primary-foreground": "#FFFFFF",
    "border": "#E1DFF3",
    "input": "#77759E",
    "focus": "#C2255C",
    "success": "#1B6B45",
    "warning": "#7A5200",
    "danger": "#B3261E",
    "info": "#1F5A87",
    "accent-1": "#FFC93C",
    "accent-2": "#FF9DBD",
    "accent-3": "#8EE0B4",
}

_HEX = re.compile(r"#[0-9A-Fa-f]{6}")

# (foreground token, background token, minimum ratio). WCAG 2.2 AA.
_PAIRS: Final = (
    ("foreground", "background", 4.5),
    ("foreground", "surface", 4.5),
    ("muted", "background", 4.5),
    ("muted", "surface", 4.5),
    ("primary-foreground", "primary", 4.5),
    ("success", "background", 4.5),
    ("warning", "background", 4.5),
    ("danger", "background", 4.5),
    ("info", "background", 4.5),
    ("input", "background", 3.0),  # control boundaries are non-text contrast
    ("focus", "background", 3.0),
    ("primary", "background", 4.5),
    ("foreground", "accent-1", 4.5),
    ("foreground", "accent-2", 4.5),
    ("foreground", "accent-3", 4.5),
    ("accent-1", "primary", 3.0),  # the focus ring on indigo areas
)


class InvalidTheme(ValueError):
    pass


@dataclass(frozen=True)
class ContrastWarning:
    foreground: str
    background: str
    ratio: float
    required: float


def _luminance(color: str) -> float:
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(int(color[i : i + 2], 16)) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(first: str, second: str) -> float:
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def merge(overrides: Mapping[str, str]) -> dict[str, str]:
    for name, value in overrides.items():
        if name not in DEFAULT_TOKENS:
            raise InvalidTheme(f"unknown token: {name!r}")
        if not isinstance(value, str) or not _HEX.fullmatch(value):
            raise InvalidTheme(f"{name} must be a #RRGGBB color")
    return DEFAULT_TOKENS | {k: v.upper() for k, v in overrides.items()}


def contrast_warnings(tokens: Mapping[str, str]) -> list[ContrastWarning]:
    return [
        ContrastWarning(fg, bg, round(ratio, 2), minimum)
        for fg, bg, minimum in _PAIRS
        if (ratio := contrast_ratio(tokens[fg], tokens[bg])) < minimum
    ]
