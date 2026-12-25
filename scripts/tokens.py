"""Loads the design tokens and measures their contrast."""

import json
import re
from pathlib import Path

THEMES = ("dark", "light")

# Avalonia's notation: #RRGGBB, or #AARRGGBB with the alpha first.
_COLOUR = re.compile(r"#(?:[0-9A-Fa-f]{2})?[0-9A-Fa-f]{6}")


def load_palette(path: Path) -> dict[str, dict[str, str]]:
    """Every colour key with its "dark" and "light" value, and its "note" if it has one."""
    palette = json.loads(path.read_text(encoding="utf-8"))
    for key, entry in palette.items():
        for theme in THEMES:
            if not _COLOUR.fullmatch(entry.get(theme, "")):
                raise ValueError(f"{key}: {theme} is missing or not #RRGGBB or #AARRGGBB")
    return palette


def _luminance(colour: str) -> float:
    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = (linear(int(colour[-6:][i:i + 2], 16) / 255) for i in (0, 2, 4))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(a: str, b: str) -> float:
    """The WCAG contrast ratio of two colours. Alpha is ignored."""
    darker, lighter = sorted((_luminance(a), _luminance(b)))
    return (lighter + 0.05) / (darker + 0.05)


def load_scale(path: Path) -> dict[str, dict]:
    """Font sizes, radii, shadows and control heights, each a dictionary by key."""
    return json.loads(path.read_text(encoding="utf-8"))
