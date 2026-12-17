#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools==4.69.1"]
# ///
"""Make the design's text font, design/fonts/InterDisplay.ttf, from the original Inter.

    tools/make-inter.py

It's in git, so this only has to run again to change what's in it or to update Inter. It downloads
the original (~900KB).

Inter Display is Inter's cut for big text. It's as wide as San Francisco at our sizes, and the
normal cut is ~5% wider.

The font can only do what the board can, so that the design can't show anything else: ASCII,
kerning, digits of equal width, and the raised colon in "1:24". The original does more on its own,
e.g. it turns "->" into an arrow. Its `tabular-nums` also makes spaces and punctuation wider.
"""

import hashlib
import io
import urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

OUT = Path(__file__).resolve().parent.parent / "design/fonts/InterDisplay.ttf"
COMMIT = "dbfdcd6cf817c18d0ea706577a40d9c490f2d821"
URL = (
    f"https://raw.githubusercontent.com/google/fonts/{COMMIT}/ofl/inter/Inter%5Bopsz%2Cwght%5D.ttf"
)
SHA256 = "29160a80ff49ddcab2c97711247e08b1fab27a484a329ce8b813d820dc559031"

ASCII = range(0x20, 0x7F)  # what the helper's board_text() lets through
DISPLAY = 32  # the end of the optical size axis
WEIGHTS = (400, 600)  # regular and semibold, and what's between them

DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
TABULAR = [f"{name}.tf" for name in DIGITS]
RAISED_COLON = "colon.case"
NAMES = {1: "Inter Display", 4: "Inter Display Regular", 6: "InterDisplay-Regular"}
FEATURES = f"""
feature tnum {{ sub [{" ".join(DIGITS)}] by [{" ".join(TABULAR)}]; }} tnum;
feature calt {{
    sub [{" ".join(DIGITS + TABULAR)}] colon' [{" ".join(DIGITS + TABULAR)}] by {RAISED_COLON};
}} calt;
"""


def download() -> bytes:
    with urllib.request.urlopen(URL) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit(f"error: {URL} isn't the file it used to be")
    return data


def main() -> None:
    font = TTFont(io.BytesIO(download()), recalcTimestamp=False)
    options = subset.Options(layout_features=["kern"], name_IDs=["*"], glyph_names=True)
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=ASCII, glyphs=[*TABULAR, RAISED_COLON])
    subsetter.subset(font)
    font = instantiateVariableFont(font, {"opsz": DISPLAY, "wght": WEIGHTS})
    addOpenTypeFeaturesFromString(font, FEATURES, tables=["GSUB"])
    for name_id, name in NAMES.items():
        font["name"].setName(name, name_id, 3, 1, 0x409)
    font.save(OUT)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024}KB)")


if __name__ == "__main__":
    main()
