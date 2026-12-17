"""Every kind of widget that the board has, two of each. A new one is in here by itself."""

import pytest
from simulator import EMPTY, PAIRS, pair, swapped_pair

KINDS = sorted(file.stem for file in PAIRS.glob("*.json"))


@pytest.mark.parametrize("kind", KINDS)
def test_two_of_them_show_the_same(sim, kind):
    """They only move, so this shows if one has something that the other doesn't.

    A minute starts right before that, and the clock's digit is still rolling in. The music is
    paused, because a new player moves its seek bar at other moments than the one from the default
    layout.
    """
    both = f"--scene paused --time 2026-12-14T15:34:58 {pair(kind)} --wait 1500"
    sim.assert_same(f"{both} {swapped_pair(kind)} --wait 32", f"{both} {pair(kind)} --wait 32")


@pytest.mark.parametrize("kind", KINDS)
def test_removed_ones_leave_nothing_behind(sim, kind):
    """LVGL uses as much memory after adding and removing them 300 times as after the first."""

    def memory_after(rounds: int) -> int:
        options = f"{pair(kind)} {EMPTY} " * rounds
        return int(*sim.printed("memory", f"{options} --wait 1000"))

    assert memory_after(300) == memory_after(1)
