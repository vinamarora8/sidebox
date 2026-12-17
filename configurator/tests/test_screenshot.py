"""screenshot.py: that it still takes one of every scene. What's on it is for people to look at."""

import struct
import subprocess
import sys
from pathlib import Path

import pytest
import screenshot

REPO = Path(__file__).parents[2]


@pytest.mark.parametrize("scene", screenshot.SCENES)
def test_every_scene(tmp_path: Path, scene: str):
    png = tmp_path / "out.png"
    options = ["--layout", "sim/layouts/copies.json", "--select", "slack-2", "--dark"]
    command = [sys.executable, screenshot.__file__, png, "--scene", scene, *options]
    subprocess.run(command, cwd=REPO, check=True)
    size = struct.unpack(">II", png.read_bytes()[16:24])  # from its header
    assert size == (screenshot.WINDOW["width"], screenshot.WINDOW["height"])
