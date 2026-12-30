"""Builds the Klype logo files. The stem of the K is a clothes peg.

uv run --with fonttools --with brotli python scripts/build_logo.py <output folder>
"""

import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

INK, INDIGO, YELLOW, SHADE = "#17153B", "#2F2DAA", "#FFC93C", "#F2A900"
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}"{attrs}>{body}</svg>'
TOP = 790  # svg y = TOP - font y

font = TTFont(Path(__file__).resolve().parents[1] / "app/static/fonts/archivo-black.woff2")
glyphs, codes = font.getGlyphSet(), font.getBestCmap()


def poly(points: list[tuple[int, int]]) -> str:
    return "M" + "L".join(f"{x} {TOP - y}" for x, y in points) + "Z"


ARMS = poly([(306, 404), (540, 688), (814, 688), (567, 405), (819, 0), (558, 0), (415, 252), (306, 163)])
# Handles open at the top, jaws meet at the bottom.
LEFT = poly([(168, -34), (168, 420), (150, 768), (52, 768), (62, 420), (74, -34)])
RIGHT = poly([(182, -34), (182, 420), (200, 768), (298, 768), (288, 420), (276, -34)])


def peg(left: str = YELLOW, right: str = SHADE, band: str = "currentColor") -> str:
    halves = "".join(
        f'<path class="peg-{side}" fill="{fill}" stroke="{fill}" stroke-linejoin="round" stroke-width="22" d="{path}"/>'
        for side, fill, path in (("l", left, LEFT), ("r", right, RIGHT))
    )
    return f'{halves}<rect fill="{band}" x="34" y="{TOP - 330}" width="282" height="74" rx="26"/>'


def letters() -> tuple[str, float]:
    x, paths = 811.0, ""
    for letter, kern in (("l", -4), ("y", -6), ("p", -14), ("e", 0)):
        glyph, pen = glyphs[codes[ord(letter)]], SVGPathPen(glyphs, ntos=lambda v: f"{v:.0f}")
        glyph.draw(TransformPen(pen, (1, 0, 0, -1, x, TOP)))
        paths += pen.getCommands()
        x += glyph.width + kern
    return paths, x - 24


def wordmark(attrs: str, **colours: str) -> str:
    paths, width = letters()
    body = f'<path fill="currentColor" d="{ARMS}{paths}"/>{peg(**colours)}'
    return SVG.format(box=f"20 0 {width - 20:.0f} 1000", attrs=attrs, body=body)


def mark(radius: int) -> str:
    body = (
        f'<rect width="1000" height="1000" rx="{radius}" fill="{INDIGO}"/>'
        f'<g transform="translate(107 111) scale(0.92)">'
        f'<path fill="currentColor" d="{ARMS}"/>{peg()}</g>'
    )
    return SVG.format(box="0 0 1000 1000", attrs=' color="#fff"', body=body)


def named(colour: str) -> str:
    return f' color="{colour}" role="img" aria-label="Klype"'


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name, svg in {
        "klype-wordmark-ink": wordmark(named(INK)),
        "klype-wordmark-white": wordmark(named("#fff")),
        "klype-wordmark-mono": wordmark(named(INK), left="currentColor", right="currentColor", band="#fff"),
        "klype-mark": mark(230),
        "klype-mark-square": mark(0),
        "logo-inline": wordmark(' class="logo" aria-hidden="true"'),
    }.items():
        (out / f"{name}.svg").write_text(svg)
