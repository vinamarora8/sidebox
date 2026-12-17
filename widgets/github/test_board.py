"""The GitHub button: scenes, touches and copies."""

import pytest
from simulator import FLIPPED

# These two have different settings
BADGES = "--layout widgets/github/layouts/badges.json"
BADGES_SWAPPED = "--layout widgets/github/layouts/badges-swapped.json"

SCENES = {
    "inbox_full": "--scene inbox_full",
    "inbox_empty": "--scene inbox_empty",
    # The badges grow along with the button
    "github_pressed": "--touch 640,640,200,0",
    # Two GitHub buttons: all (blue) and unread (green) on the left, only read (orange) on the right
    "badges": BADGES,
}


@pytest.mark.parametrize("name", SCENES)
def test_scene(sim, name):
    sim.save_scene(name, SCENES[name])


def test_tap(sim):
    assert sim.actions("--tap 640,640") == ["github.open"]


def test_tap_on_a_badge(sim):
    assert sim.actions("--tap 678,602 --tap 678,678") == ["github.open", "github.open"]


def test_tap_with_no_badges(sim):
    assert sim.actions("--scene inbox_empty --tap 640,640") == ["github.open"]


def test_drag_off_the_button_cancels(sim):
    assert sim.actions("--swipe 640,640,640,540") == []


def test_flipped(sim):
    assert sim.actions(f"{FLIPPED} --tap 80,80") == ["github.open"]


def test_two_buttons_both_work(sim):
    assert sim.actions(f"{BADGES} --tap 220,360 --tap 500,360") == [
        "github.open",
        'github.open widget="github-2"',
    ]


def test_two_buttons_have_their_own_badges(sim):
    """It shows when they trade places."""
    sim.assert_different(
        f"{BADGES} --wait 400 {BADGES_SWAPPED} --wait 400",
        f"{BADGES} --wait 400 {BADGES} --wait 400",
    )
