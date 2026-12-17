"""Render the blurred backdrop for album covers, with the code the real helper uses.

    uv run --project host tools/make-backdrops.py cover.png out.png   # for the simulator's
                                                                      # --backdrop
    uv run --project host tools/make-backdrops.py --design DIR        # the design's tracks, as
                                                                      # DIR/0.png, 1.png, ...

The simulator's build runs the second one on its own (see sim/CMakeLists.txt).
"""

import argparse
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from sidebox_host.backdrop import BACKDROP_SIDE, backdrop

DESIGN = Path(__file__).resolve().parent.parent / "widgets/player/design.js"
COVER_SIDE = 304  # the box the design's covers are drawn in


def design_covers() -> list[Image.Image]:
    """The covers of the design's tracks (TRACKS), drawn like its coverUrl()."""
    number, color = r"(\d+)", r"'(#\w{6})'"
    circle = rf"\[{number}, {number}, {number}, {color}\]"
    cover = rf"bg: {color}, sun: {circle}, band: \[{number}, {color}\], dot: {circle}"
    found = re.findall(cover, DESIGN.read_text())
    if not found:
        raise SystemExit(f"error: no covers in {DESIGN}")
    return [draw_cover(*fields) for fields in found]


def draw_cover(bg, sun_x, sun_y, sun_r, sun, band_y, band, dot_x, dot_y, dot_r, dot) -> Image.Image:
    img = Image.new("RGB", (COVER_SIDE, COVER_SIDE), bg)
    draw = ImageDraw.Draw(img)
    draw.circle((int(sun_x), int(sun_y)), int(sun_r), sun)
    draw.rectangle((0, int(band_y), COVER_SIDE, COVER_SIDE), band)
    draw.circle((int(dot_x), int(dot_y)), int(dot_r), dot)
    return img


def save_backdrop(cover: Image.Image, path: Path) -> None:
    """As a PNG that converts back to the exact RGB565 pixels when the low bits are dropped."""
    pixels = np.frombuffer(backdrop(cover), dtype="<u2").reshape(BACKDROP_SIDE, BACKDROP_SIDE)
    r, g, b = pixels >> 11, pixels >> 5 & 0x3F, pixels & 0x1F
    rgb = np.stack([r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2], axis=-1)
    Image.fromarray(rgb.astype(np.uint8)).save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render the blurred backdrop for album covers")
    parser.add_argument("--design", type=Path, metavar="DIR", help="the design's tracks, into DIR")
    parser.add_argument("cover", type=Path, nargs="?")
    parser.add_argument("out", type=Path, nargs="?")
    args = parser.parse_args()
    if args.design:
        args.design.mkdir(parents=True, exist_ok=True)
        for i, cover in enumerate(design_covers()):
            save_backdrop(cover, args.design / f"{i}.png")
    elif args.out:
        save_backdrop(Image.open(args.cover).convert("RGB"), args.out)
    else:
        parser.error("give a cover and an output file, or --design")


if __name__ == "__main__":
    main()
