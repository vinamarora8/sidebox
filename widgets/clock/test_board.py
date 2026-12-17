"""The clock: scenes."""

import pytest

SCENES = {
    # 3:34 -> 3:35, only the last digit is rolling in
    "minute": "--time 2026-12-14T15:34:59 --wait 550",
    # 9:59 -> 10:00, every digit is rolling in
    "hour": "--time 2026-12-14T09:59:59 --wait 550",
}


@pytest.mark.parametrize("name", SCENES)
def test_scene(sim, name):
    sim.save_scene(name, SCENES[name])
