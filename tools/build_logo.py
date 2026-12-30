"""Draws the Febro Development logo: the top arm of the F carries on and becomes the D.

uv run --with fonttools --with brotli python tools/build_logo.py
"""

from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
INK, RED, SKY = "#17212b", "#e8502a", "#c9e0f6"
F = "M0 0H38V18H18V29H35V47H18V77H0Z"
D = "M38 0H39.5A38.5 38.5 0 0 1 39.5 77H28V59H39.5A20.5 20.5 0 0 0 39.5 18H38Z"
SIZE = 0.036  # font units to logo units

font = instantiateVariableFont(TTFont(ROOT / "public/fonts/archivo.woff2"), {"wght": 740, "wdth": 112})
glyphs, codes = font.getGlyphSet(), font.getBestCmap()


def words(text: str, x: float, y: float) -> tuple[str, float]:
    paths = ""
    for letter in text:
        glyph, pen = glyphs[codes[ord(letter)]], SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
        glyph.draw(TransformPen(pen, (SIZE, 0, 0, -SIZE, x, y)))
        paths += pen.getCommands()
        x += (glyph.width - 16) * SIZE
    return paths, x


def svg(box: str, body: str, attrs: str = "") -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}"{attrs}>{body}</svg>\n'


def mark(ink: str) -> str:
    return f'<path fill="{ink}" d="{F}"/><path fill="{RED}" d="{D}"/>'


def lockup(ink: str, attrs: str) -> str:
    top, one = words("Febro", 95, 33.5)
    low, two = words("Development", 95, 72)
    return svg(f"0 -2 {max(one, two) + 1:.0f} 85", f'{mark(ink)}<path fill="{ink}" d="{top}{low}"/>', attrs)


def icon() -> str:
    return svg(
        "0 0 128 128",
        f'<rect width="128" height="128" rx="29" fill="{SKY}"/><g transform="translate(17 19.4) scale(1.16)">{mark(INK)}</g>',
    )


named = ' role="img" aria-label="Febro Development"'
for path, text in {
    "src/logo.svg": lockup("currentColor", ' class="logo" aria-hidden="true"'),
    "public/img/febro-development-ink.svg": lockup(INK, named),
    "public/img/febro-development-white.svg": lockup("#fff", named),
    "public/icon.svg": icon(),
}.items():
    (ROOT / path).write_text(text)
