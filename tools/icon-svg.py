#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools==4.69.1"]
# ///
"""Print an icon from Font Awesome as an <svg> for a design.js, the same one as on the board.

    tools/icon-svg.py F198 46        # its codepoint, and its size in THEME_ICON()

Only for the page: the board has the icon from its font.
"""

import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

FONT = Path(__file__).parent.parent / "design/fonts/FontAwesome5-Solid+Brands+Regular.woff"

codepoint, px = int(sys.argv[1], 16), int(sys.argv[2])
font = TTFont(FONT)
name = font.getBestCmap().get(codepoint)
if name is None:
    sys.exit(f"error: {FONT.name} has no icon U+{codepoint:X}")
glyph = font.getGlyphSet()[name]
em = font["head"].unitsPerEm  # as tall as every icon's box
pen = SVGPathPen(None, ntos="{:g}".format)
glyph.draw(TransformPen(pen, (1, 0, 0, -1, 0, font["hhea"].ascent)))  # in a font, y goes up
print(
    f'<svg width="{glyph.width * px / em:g}" height="{px}" viewBox="0 0 {glyph.width} {em}" '
    f'fill="currentColor" aria-hidden="true"><path d="{pen.getCommands()}"/></svg>'
)
