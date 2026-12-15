#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools==4.69.1"]
# ///
"""Convert the design's fonts (the type tokens in design/style.css) into LVGL fonts in ui/fonts/.

No need to run this by hand: the simulator and firmware builds do it when a font is missing or
older than this script (see ui/fonts.cmake).

Text is San Francisco, which Apple licenses for Apple platforms only. So it's read from this
Mac's system fonts, and ui/fonts/ stays out of git.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "ui/fonts"
SAN_FRANCISCO = Path("/System/Library/Fonts/SFNS.ttf")
BEBAS_NEUE = ROOT / "design/fonts/BebasNeue-Regular.ttf"
LV_FONT_CONV = "lv_font_conv@1.5.3"

ASCII = (0x20, 0x7E)  # what the helper's board_text() lets through

# Glyphs the browser swaps in for a character. LVGL can't, so the swap is made in the font.
DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
TABULAR = {str(i): f"{name}.tnum" for i, name in enumerate(DIGITS)}  # tabular-nums in style.css
RAISED_COLON = {":": "colon.uc"}  # between digits, as in "1:24"


def san_francisco(px: int, weight: int, swaps: dict[str, str]) -> TTFont:
    """San Francisco the way the browser shows it at this size, as a plain ASCII font.

    SF is a variable font, and the browser picks its optical size and tracking by font size.
    lv_font_conv only sees a font's defaults, so both get baked in.
    """
    font = TTFont(SAN_FRANCISCO)
    tracking = round(interpolate(font["trak"].horizData[0.0], px))
    for table in font["cmap"].tables:
        if table.isUnicode():
            table.cmap.update({ord(char): glyph for char, glyph in swaps.items()})

    options = subset.Options(layout_features=["kern"])
    options.drop_tables += ["MERG", "meta", "trak"]
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=range(ASCII[0], ASCII[1] + 1))
    subsetter.subset(font)
    font = instantiateVariableFont(font, {"wght": weight, "opsz": px, "wdth": 100, "GRAD": 400})

    widths = font["hmtx"].metrics
    for glyph, (advance, left_bearing) in widths.items():
        widths[glyph] = (advance + tracking, left_bearing)
    return font


def interpolate(points: dict[float, float], x: float) -> float:
    below = max(p for p in points if p <= x)
    above = min(p for p in points if p >= x)
    if below == above:
        return points[below]
    return points[below] + (points[above] - points[below]) * (x - below) / (above - below)


def convert(ttf: Path, out: Path, px: int, *options: str) -> None:
    """Write `ttf` as an LVGL font, named after the output file."""
    # Browsers on a Mac don't hint, and hinting makes the 40px font 2px shorter
    args = ["--font", ttf, "--autohint-off", *options]
    args += ["--size", str(px), "--bpp", "4", "--no-compress"]
    args += ["--format", "lvgl", "--lv-include", "lvgl.h", "-o", out]
    subprocess.run(["npx", "--yes", LV_FONT_CONV, *args], check=True)


def main() -> None:
    if not SAN_FRANCISCO.exists():
        sys.exit(f"error: {SAN_FRANCISCO} not found. The fonts can only be built on a Mac.")
    if not shutil.which("npx"):
        sys.exit("error: npx not found, it runs lv_font_conv. Install Node: brew install node")

    OUT.mkdir(exist_ok=True)
    # Move the fonts in place at the end: another build may be reading (or making) them too
    with tempfile.TemporaryDirectory(dir=OUT) as tmp_dir:
        tmp = Path(tmp_dir)
        for name, px, weight, swaps in (
            ("font_20", 20, 400, TABULAR | RAISED_COLON),
            ("font_24", 24, 400, TABULAR),
            ("font_40", 40, 600, TABULAR),
        ):
            ttf = tmp / f"{name}.ttf"
            san_francisco(px, weight, swaps).save(ttf)
            convert(ttf, tmp / f"{name}.c", px, "--range", f"{ASCII[0]}-{ASCII[1]}")
        # No kerning: the design places the clock's digits one by one
        convert(BEBAS_NEUE, tmp / "font_clock.c", 138, "--symbols", "0123456789:", "--no-kerning")
        for font in tmp.glob("*.c"):
            os.replace(font, OUT / font.name)


if __name__ == "__main__":
    main()
