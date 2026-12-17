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
"""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
INTER_DISPLAY = ROOT / "design/fonts/InterDisplay.ttf"  # made by tools/make-inter.py
BEBAS_NEUE = ROOT / "design/fonts/BebasNeue-Regular.ttf"
FONT_AWESOME = ROOT / "design/fonts/FontAwesome5-Solid+Brands+Regular.woff"  # LVGL's own copy
LV_FONT_CONV = "lv_font_conv@1.5.3"

ASCII = (0x20, 0x7E)  # what the helper's board_text() lets through

# Glyphs the browser swaps in for a character. LVGL can't, so the swap is made in the font.
DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
TABULAR = {str(i): f"{name}.tf" for i, name in enumerate(DIGITS)}  # tabular-nums in theme.css
RAISED_COLON = {":": "colon.case"}  # between digits, as in "1:24"

# (line height, baseline) of the text fonts. By default they'd come from the tallest and the lowest
# glyph, which is "|" for both: it's a lot bigger than a letter, so all text would sit too low.
TEXT_METRICS = {20: (20, 4), 24: (24, 5), 40: (40, 8)}

# The sizes of the icon fonts, with the (line height, baseline) of LVGL's Montserrat font of that
# size. By default they'd come from the icons' own height, which puts a centered icon 1px lower.
# That's where the design has the 46px ones, so their baseline is 1px lower than Montserrat's.
ICON_SIZES = {36: (40, 7), 46: (50, 8), 72: (72, 9)}


def inter_display(weight: int, swaps: dict[str, str]) -> TTFont:
    """Inter Display in one weight, with the glyphs that the browser would swap in.

    It's a variable font, and lv_font_conv only sees the default weight.
    """
    font = instantiateVariableFont(TTFont(INTER_DISPLAY), {"wght": weight})
    for table in font["cmap"].tables:
        table.cmap.update({ord(char): glyph for char, glyph in swaps.items()})
    return font


def convert(ttf: Path, out: Path, px: int, *options: str) -> None:
    """Write `ttf` as an LVGL font, named after the output file."""
    args = ["--font", ttf, *options]
    args += ["--size", str(px), "--bpp", "4", "--no-compress"]
    args += ["--format", "lvgl", "--lv-include", "lvgl.h", "-o", out]
    subprocess.run(["npx", "--yes", LV_FONT_CONV, *args], check=True)


def set_metrics(out: Path, metrics: tuple[int, int]) -> None:
    code = out.read_text()
    for field, value in zip(("line_height", "base_line"), metrics, strict=True):
        code, count = re.subn(rf"(\.{field} = )\d+", rf"\g<1>{value}", code)
        if count != 1:
            sys.exit(f"error: can't set {field} in {out.name}. Did lv_font_conv's output change?")
    out.write_text(code)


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
    set_metrics(out, ICON_SIZES[px])


def main(out: Path, icon_list: Path) -> None:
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
            inter_display(weight, swaps).save(ttf)
            convert_text(ttf, out / f"{name}.c", px, "--range", f"{ASCII[0]}-{ASCII[1]}")
            set_metrics(out / f"{name}.c", TEXT_METRICS[px])
    # No kerning: the design places the clock's digits one by one
    clock = ("--symbols", "0123456789:", "--no-kerning")
    convert_text(BEBAS_NEUE, out / "font_clock.c", 120, *clock)
    for px in ICON_SIZES:
        convert_icons(out / f"font_icons_{px}.c", px, icons[px])


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
