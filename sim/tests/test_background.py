"""The screen behind the widgets when a background setting changes."""

import json

from PIL import Image
from simulator import DEFAULT, REPO


def background(tmp_path, **settings):
    layout = json.loads((REPO / "host/sidebox_host/default_layout.json").read_text())
    file = tmp_path / "layout.json"
    file.write_text(json.dumps(layout | {"background": settings}))
    return f"--layout {file}"


def test_turn_artwork_off_and_back_on(sim, tmp_path):
    off = background(tmp_path, artwork=False)
    sim.assert_different(f"{off} --wait 100", "--wait 100")
    sim.assert_same(f"{off} --wait 100 {DEFAULT} --wait 100", "--wait 200")


def test_skip_keeps_the_background_and_changes_the_cover(sim, tmp_path):
    off = background(tmp_path, artwork=False)
    first = Image.open(sim.screenshot(f"{off} --wait 700")).convert("RGB")
    second = Image.open(sim.screenshot(f"{off} --tap 656,438 --wait 700")).convert("RGB")
    margin = (0, 0, 720, 16)
    cover = (186, 256, 394, 464)
    assert first.crop(margin).tobytes() == second.crop(margin).tobytes()
    assert first.crop(cover).tobytes() != second.crop(cover).tobytes()


def test_color_when_there_is_no_cover(sim, tmp_path):
    red = background(tmp_path, color="#ff0000")
    sim.assert_same(f"{red} --wait 100", "--wait 100")
    screen = Image.open(sim.screenshot(f"--scene idle {red} --wait 100")).convert("RGB")
    assert screen.getpixel((0, 0)) == (255, 0, 0)
