"""The focus timer: scenes, touches and copies."""

import pytest
from simulator import pair

PAIR = pair("timer")
# These two have different lengths
TIMERS = "--layout widgets/timer/layouts/timers.json"
TIMERS_SWAPPED = "--layout widgets/timer/layouts/timers-swapped.json"

SCENES = {
    "timer_idle": TIMERS,
    # Only the one on the left
    "timer_started": f"{TIMERS} --tap 220,360 --wait 400",
    "timer_running": f"--scene timer_running {TIMERS}",
    "timer_done": f"--scene timer_done {TIMERS}",
    # The ring grows along with the button
    "timer_pressed": f"--scene timer_running {TIMERS} --touch 220,360,200,0",
}


@pytest.mark.parametrize("name", SCENES)
def test_scene(sim, name):
    sim.save_scene(name, SCENES[name])


def test_two_timers_say_which_one_it_was(sim):
    assert sim.actions(f"{PAIR} --tap 80,80 --tap 640,640") == [
        "timer.toggle",
        'timer.toggle widget="timer-2"',
    ]


def test_tap_on_the_ring(sim):
    """The ring is on top of the button, and doesn't keep the touch."""
    assert sim.actions(f"--scene timer_running {PAIR} --tap 80,27") == ["timer.toggle"]


def test_drag_off_the_button_cancels(sim):
    assert sim.actions(f"{PAIR} --swipe 80,80,80,180") == []


@pytest.mark.parametrize("scene", ["timer_running", "timer_done"])
def test_back_to_idle(sim, scene):
    """Nothing of what it showed stays."""
    tap_both = "--tap 220,360 --tap 500,360"
    sim.assert_same(f"--scene {scene} {TIMERS} {tap_both} --wait 400", f"{TIMERS} --wait 400")


def test_two_timers_have_their_own_time(sim):
    """It shows when they trade places."""
    started = f"{TIMERS} --tap 220,360 --tap 500,360"
    sim.assert_different(f"{started} {TIMERS_SWAPPED} --wait 400", f"{started} {TIMERS} --wait 400")
