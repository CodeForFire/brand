#!/usr/bin/env python3
"""Renders docs/overview.png, the picture in the README. Run it after changing the brand.

Needs rsvg-convert. The fonts come from fonts/, whatever is installed on the machine.
"""

import os
import re
import subprocess
import tempfile
from pathlib import Path

from render_icons import APPS, GLYPH_SHARE, app_master, tile_svg
from tokens import load_palette

ROOT = Path(__file__).resolve().parent.parent
WIDTH, HEIGHT = 1600, 1180
NAMES = {"fwassist": "FwAssist", "lagebuch": "Lagebuch", "freizeichen": "Freizeichen"}
SWATCHES = ("AppBg", "Surface", "SurfaceRaised", "SurfaceTop", "BorderStrong", "TextMuted", "TextSecondary",
            "TextPrimary", "Signal", "SignalDeep", "Error", "Amber", "Active", "Incoming", "Focus")
SAMPLES = (("Oswald", 600, 54, "Einsatz läuft"), ("Barlow", 400, 34, "Kurze, klare Sätze zum Lesen im Stehen."),
           ("JetBrains Mono", 500, 40, "Florian 40/1  12:34"))


def _place(svg: str, x: float, y: float, height: float) -> str:
    view = re.search(r'viewBox="([^"]+)"', svg)[1]
    _, _, w, h = map(float, view.split())
    content = re.search(r"<svg[^>]*>(.*)</svg>", svg, re.DOTALL)[1]
    return f'<svg x="{x}" y="{y}" width="{height * w / h:g}" height="{height}" viewBox="{view}">{content}</svg>'


def _text(x: float, y: float, size: float, colour: str, text: str, family: str = "Barlow", weight: int = 400) -> str:
    return (f'<text x="{x}" y="{y}" font-family="{family}" font-weight="{weight}" font-size="{size}" '
            f'fill="{colour}">{text}</text>')


def overview() -> str:
    palette = load_palette(ROOT / "tokens/palette.json")
    colour = lambda name, theme="dark": palette[f"{name}Color"][theme]  # noqa: E731
    ink, quiet = colour("TextPrimary"), colour("TextSecondary")
    logo = lambda name: (ROOT / "logo" / f"helmet-{name}.svg").read_text(encoding="utf-8")  # noqa: E731

    parts = [f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{colour("AppBg")}"/>',
             _place(logo("badge"), 60, 50, 280), _place(logo("on-dark"), 400, 80, 150),
             _text(570, 180, 76, ink, "CodeForFire", "Oswald", 600),
             f'<rect x="400" y="250" width="500" height="80" rx="12" fill="{colour("AppBg", "light")}"/>',
             _place(logo("on-light"), 416, 258, 64),
             _text(500, 303, 36, colour("TextPrimary", "light"), "CodeForFire", "Oswald", 600)]

    for i, app in enumerate(APPS):
        x = 980 + i * 200
        glyph = (ROOT / "icons" / app / "glyph.svg").read_text(encoding="utf-8")
        tile = tile_svg(glyph, macos=False, glyph_share=GLYPH_SHARE[app])
        parts += [f'<clipPath id="tile{i}"><rect x="{x}" y="50" width="140" height="140" rx="32"/></clipPath>',
                  f'<g clip-path="url(#tile{i})">{_place(tile, x, 50, 140)}</g>',
                  _text(x, 222, 22, quiet, NAMES[app])]
    for i, app in enumerate(("lagebuch", "freizeichen")):
        parts.append(_place(app_master(app, 128).read_text(encoding="utf-8"), 1180 + i * 200, 245, 96))
    parts.append(_text(980, 300, 22, quiet, "Windows, Linux"))

    for row, theme in enumerate(("dark", "light")):
        top = 390 + row * 220
        parts += [f'<rect x="60" y="{top}" width="1480" height="190" rx="12" fill="{colour("Surface", theme)}" '
                  f'stroke="{colour("Hairline", theme)}"/>',
                  _text(84, top + 40, 24, colour("TextPrimary", theme), theme.title(), "Oswald", 600)]
        for i, name in enumerate(SWATCHES):
            x = 84 + i * 96
            parts += [f'<rect x="{x}" y="{top + 58}" width="84" height="64" rx="8" fill="{colour(name, theme)}" '
                      f'stroke="{colour("BorderStrong", theme)}"/>',
                      _text(x, top + 143, 13, colour("TextPrimary", theme), name),
                      _text(x, top + 163, 13, colour("TextSecondary", theme), colour(name, theme), "JetBrains Mono")]

    for i, (family, weight, size, sample) in enumerate(SAMPLES):
        y = 900 + i * 96
        parts += [_text(60, y, 22, quiet, family), _text(330, y, size, ink, sample, family, weight)]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}">' + "".join(parts) + "</svg>")


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        config = Path(folder, "fonts.conf")
        config.write_text(f'<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig>'
                          f"<dir>{ROOT / 'fonts'}</dir><cachedir>{folder}</cachedir></fontconfig>", encoding="utf-8")
        subprocess.run(["rsvg-convert", "--width", str(WIDTH), "--output", str(ROOT / "docs/overview.png")],
                       input=overview().encode(), env=os.environ | {"FONTCONFIG_FILE": str(config)}, check=True)


if __name__ == "__main__":
    main()
