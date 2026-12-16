#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools==4.69.1"]
# ///
"""Convert the design's fonts (the type tokens in design/theme.css) and icons into LVGL fonts in
ui/fonts/.

No need to run this by hand: the simulator and firmware builds do it when a font is missing or
older than this script (see ui/fonts.cmake).

Text is San Francisco, which Apple licenses for Apple platforms only. So it's read from this
Mac's system fonts, and ui/fonts/ stays out of git.
"""

import os
import re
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
FONT_AWESOME = ROOT / "design/fonts/FontAwesome5-Solid+Brands+Regular.woff"  # LVGL's own copy
LV_FONT_CONV = "lv_font_conv@1.5.3"

ASCII = (0x20, 0x7E)  # what the helper's board_text() lets through

# Glyphs the browser swaps in for a character. LVGL can't, so the swap is made in the font.
DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
TABULAR = {str(i): f"{name}.tnum" for i, name in enumerate(DIGITS)}  # tabular-nums in theme.css
RAISED_COLON = {":": "colon.uc"}  # between digits, as in "1:24"

# The icons ui/ uses at each size, as codepoints from LVGL's lv_symbol_def.h, or else from
# ui/theme.h. LVGL draws an empty box for one that isn't listed.
ICONS_36 = (0xF048, 0xF04B, 0xF04C, 0xF051)  # PREV, PLAY, PAUSE, NEXT
# MIC_SLASH, COFFEE, CROP, LOCK, GITHUB, SLACK
ICONS_46 = (0xF131, 0xF0F4, 0xF565, 0xF023, 0xF09B, 0xF198)
ICONS_72 = (0xF001,)  # AUDIO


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
    args = ["--font", ttf, *options]
    args += ["--size", str(px), "--bpp", "4", "--no-compress"]
    args += ["--format", "lvgl", "--lv-include", "lvgl.h", "-o", out]
    subprocess.run(["npx", "--yes", LV_FONT_CONV, *args], check=True)


def convert_text(ttf: Path, out: Path, px: int, *options: str) -> None:
    # Browsers on a Mac don't hint, and hinting makes the 40px font 2px shorter
    convert(ttf, out, px, "--autohint-off", *options)


def convert_icons(out: Path, px: int, icons: tuple[int, ...], line: tuple[int, int]) -> None:
    """The same pixels as the icons in LVGL's Montserrat fonts, which are made with hinting on.

    `line` is the (line height, baseline) of the Montserrat font of that size. By default they'd
    come from the icons' own height, which puts a centered icon 1px lower. That's where the design
    has the 46px ones, so their baseline is 1px lower than Montserrat's.
    """
    convert(FONT_AWESOME, out, px, "--range", ",".join(map(hex, icons)))
    code = out.read_text()
    for field, value in zip(("line_height", "base_line"), line, strict=True):
        code, count = re.subn(rf"(\.{field} = )\d+", rf"\g<1>{value}", code)
        if count != 1:
            sys.exit(f"error: can't set {field} in {out.name}. Did lv_font_conv's output change?")
    out.write_text(code)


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
            convert_text(ttf, tmp / f"{name}.c", px, "--range", f"{ASCII[0]}-{ASCII[1]}")
        # No kerning: the design places the clock's digits one by one
        clock = ("--symbols", "0123456789:", "--no-kerning")
        convert_text(BEBAS_NEUE, tmp / "font_clock.c", 120, *clock)
        convert_icons(tmp / "font_icons_36.c", 36, ICONS_36, line=(40, 7))
        convert_icons(tmp / "font_icons_46.c", 46, ICONS_46, line=(50, 8))
        convert_icons(tmp / "font_icons_72.c", 72, ICONS_72, line=(72, 9))
        for font in tmp.glob("*.c"):
            os.replace(font, OUT / font.name)


if __name__ == "__main__":
    main()
