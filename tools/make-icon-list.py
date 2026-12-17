#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""List the Font Awesome icons that the UI uses, with their sizes, for tools/make-fonts.py.

    tools/make-icon-list.py <output.txt> <source.c>...

No need to run this by hand: the simulator and firmware builds do it when a widget was added,
removed or changed (see ui/fonts.cmake).

An icon is every `THEME_ICON(46, "\\uF198")`: its size, and its codepoint in Font Awesome.
"""

import re
import sys
from pathlib import Path

ICON = re.compile(r'THEME_ICON\((\d+), "\\u([0-9a-fA-F]{4})"\)')
# An icon written in any other way wouldn't get into the fonts. LVGL has names for some, but its
# own fonts with them aren't on the board.
UNKNOWN = re.compile(r"THEME_ICON\(.*|LV_SYMBOL_\w+|\\u\w*")


def icons_in(source: Path) -> list[tuple[int, int]]:
    code = source.read_text()
    unknown = UNKNOWN.search(ICON.sub("", code))
    if unknown:
        raise SystemExit(
            f"error: `{unknown[0]}` in {source} would be an empty box on the board. Write an icon "
            'as THEME_ICON(46, "\\uF198"), with its size and its codepoint in Font Awesome 5'
        )
    return [(int(px), int(codepoint, 16)) for px, codepoint in ICON.findall(code)]


out, *sources = map(Path, sys.argv[1:])
icons = sorted({icon for source in sources for icon in icons_in(source)})
text = "".join(f"{px} {codepoint:#x}\n" for px, codepoint in icons)
# Only touch the file if it's different, or every edit of a widget would make the fonts again
if not out.exists() or out.read_text() != text:
    out.write_text(text)
