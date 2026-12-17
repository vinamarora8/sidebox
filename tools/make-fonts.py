#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools==4.69.1"]
# ///
"""Convert the design's fonts (the type tokens in design/theme.css) and icons into LVGL fonts.

    tools/make-fonts.py <output folder> <icons.txt>

No need to run this by hand: the simulator and firmware builds do it when a font is missing or
older than this script, or when the UI uses other icons (see ui/fonts.cmake). The list of those is
from tools/make-icon-list.py.

Text is San Francisco, which Apple licenses for Apple platforms only. So it's read from this
Mac's system fonts, and the result stays out of git.
"""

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
SAN_FRANCISCO = Path("/System/Library/Fonts/SFNS.ttf")
BEBAS_NEUE = ROOT / "design/fonts/BebasNeue-Regular.ttf"
FONT_AWESOME = ROOT / "design/fonts/FontAwesome5-Solid+Brands+Regular.woff"  # LVGL's own copy
LV_FONT_CONV = "lv_font_conv@1.5.3"

ASCII = (0x20, 0x7E)  # what the helper's board_text() lets through

# Glyphs the browser swaps in for a character. LVGL can't, so the swap is made in the font.
DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
TABULAR = {str(i): f"{name}.tnum" for i, name in enumerate(DIGITS)}  # tabular-nums in theme.css
RAISED_COLON = {":": "colon.uc"}  # between digits, as in "1:24"

# The sizes of the icon fonts, with the (line height, baseline) of LVGL's Montserrat font of that
# size. By default they'd come from the icons' own height, which puts a centered icon 1px lower.
# That's where the design has the 46px ones, so their baseline is 1px lower than Montserrat's.
ICON_SIZES = {36: (40, 7), 46: (50, 8), 56: (56, 7), 64: (64, 8), 72: (72, 9)}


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


def read_icons(listing: Path) -> dict[int, list[int]]:
    """The codepoints of the icons that the UI uses at each size."""
    icons = {px: [] for px in ICON_SIZES}
    font_awesome = TTFont(FONT_AWESOME).getBestCmap()
    for line in listing.read_text().splitlines():
        px, codepoint = (int(number, 0) for number in line.split())
        icon = f'THEME_ICON({px}, "\\u{codepoint:X}")'
        if px not in ICON_SIZES:
            sizes = ", ".join(map(str, ICON_SIZES))
            sys.exit(f"error: {icon} has a size that there's no icon font for. There are: {sizes}")
        if codepoint not in font_awesome:
            sys.exit(f"error: {icon} isn't in {FONT_AWESOME.name}. Is that its codepoint?")
        icons[px].append(codepoint)
    return icons


def convert_icons(out: Path, px: int, icons: list[int]) -> None:
    """The same pixels as the icons in LVGL's Montserrat fonts, which are made with hinting on."""
    if not icons:
        where = "tools/make-fonts.py, ui/fonts.cmake and ui/theme.h"
        sys.exit(f"error: no icon is {px}px anymore. Delete that size from {where}")
    convert(FONT_AWESOME, out, px, "--range", ",".join(map(hex, icons)))
    code = out.read_text()
    for field, value in zip(("line_height", "base_line"), ICON_SIZES[px], strict=True):
        code, count = re.subn(rf"(\.{field} = )\d+", rf"\g<1>{value}", code)
        if count != 1:
            sys.exit(f"error: can't set {field} in {out.name}. Did lv_font_conv's output change?")
    out.write_text(code)


def main(out: Path, icon_list: Path) -> None:
    if not SAN_FRANCISCO.exists():
        sys.exit(f"error: {SAN_FRANCISCO} not found. The fonts can only be built on a Mac.")
    if not shutil.which("npx"):
        sys.exit("error: npx not found, it runs lv_font_conv. Install Node: brew install node")

    icons = read_icons(icon_list)
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name, px, weight, swaps in (
            ("font_20", 20, 400, TABULAR | RAISED_COLON),
            ("font_24", 24, 400, TABULAR),
            ("font_40", 40, 600, TABULAR),
        ):
            ttf = Path(tmp) / f"{name}.ttf"
            san_francisco(px, weight, swaps).save(ttf)
            convert_text(ttf, out / f"{name}.c", px, "--range", f"{ASCII[0]}-{ASCII[1]}")
    # No kerning: the design places the clock's digits one by one
    clock = ("--symbols", "0123456789:", "--no-kerning")
    convert_text(BEBAS_NEUE, out / "font_clock.c", 120, *clock)
    for px in ICON_SIZES:
        convert_icons(out / f"font_icons_{px}.c", px, icons[px])


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
