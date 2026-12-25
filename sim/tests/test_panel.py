"""What a widget opens over the others. The one here, sim/opener.c, is only for tests."""

import pytest
from simulator import DEFAULT, EMPTY, pair

PANELS = "--layout sim/layouts/panels.json"

# In the top left corner: (24, 24) to (416, 346). The first one fades, the other is gone at once
FADES = f"{PANELS} --tap 80,80"
CUTS = f"{PANELS} --tap 220,80"
DONE = "--tap 220,185"  # the button in either

AROUND = "--tap 640,300"  # the player's title, where a tap does nothing
MIC = "--tap 360,80"  # under the panel
LOCK = "--tap 640,80"  # next to it
GONE = "--wait 300"

RUN_LOCK = 'macro.run id="lock"'
RUN_MIC = 'macro.run id="mic" on=true'
CLOSES = ["opener.closing", "opener.closed"]

HOLD = "--touch 80,80,600"  # long enough to open it, with the finger still down

SCENES = {
    "panel": FADES,
    "panel_fading_in": f"{PANELS} --touch 80,80,80,48",
    "panel_fading_out": f"{FADES} --touch 640,300,48,0",
    "panel_in_the_corner": f"{PANELS} --tap 640,640",
}


@pytest.mark.parametrize("name", SCENES)
def test_scene(sim, name):
    sim.save_scene(name, SCENES[name])


# --- What's in it -------------------------------------------------------------------------------


def test_action_from_inside(sim):
    assert sim.actions(f"{FADES} {DONE} {GONE}") == ["opener.done", *CLOSES]


def test_action_has_the_name_of_its_widget(sim):
    """Two of the same kind, in opposite corners."""
    second = f"{pair('opener-fades')} --tap 640,640 --tap 500,535 {GONE}"
    assert sim.actions(second) == [
        f'{action} widget="fades-2"' for action in ["opener.done", *CLOSES]
    ]


def test_works_on_another_page(sim):
    second_page = f"{PANELS} --swipe 430,650,130,650 --wait 400"
    assert sim.actions(f"{second_page} --tap 360,360 --tap 360,360 {GONE}") == [
        f'{action} widget="second"' for action in ["opener.done", *CLOSES]
    ]


# --- What's under it and around it --------------------------------------------------------------


def test_covered_widgets_get_no_touches(sim):
    assert sim.actions(f"{FADES} {MIC} --tap 80,80") == []


def test_touch_around_it_only_closes_it(sim):
    assert sim.actions(f"{FADES} {LOCK} {GONE}") == CLOSES


def test_the_others_work_as_soon_as_it_is_closing(sim):
    closing = f"{FADES} --touch 640,300,32,32"
    assert sim.actions(f"{closing} --touch 640,80,32,32 {GONE}") == [
        "opener.closing",
        RUN_LOCK,
        "opener.closed",
    ]


@pytest.mark.parametrize("panel", [FADES, CUTS])
def test_drag_around_it_only_closes_it(sim, panel):
    """It would seek, and the finger is still down long after the panel is gone."""
    drag = "--drag 500,521,650,521,600"
    assert "opener.closed" in sim.actions(f"{panel} {drag}")
    assert not any("seek" in action for action in sim.actions(f"{panel} {drag}"))
    assert any("seek" in action for action in sim.actions(f"{PANELS} {drag}"))


@pytest.mark.parametrize("panel", [FADES, CUTS])
@pytest.mark.parametrize(
    "swipe",
    [f"--drag 400,185,100,185,600 {AROUND}", "--drag 640,650,340,650,600"],
    ids=["in_it", "around_it"],
)
def test_swipe_does_not_turn_the_page(sim, panel, swipe):
    assert sim.actions(f"{panel} {swipe} {GONE} {LOCK}")[-1] == RUN_LOCK


def test_pages_can_be_swiped_again_after_it(sim):
    swipe = "--swipe 430,650,130,650 --wait 400"
    lock_on_second = "--tap 80,640"
    assert sim.actions(f"{CUTS} {AROUND} {swipe} {lock_on_second}") == [
        "opener.closed",
        'macro.run id="lock" widget="lock-2"',
    ]


# --- Closing ------------------------------------------------------------------------------------


def test_leaves_nothing_on_the_screen(sim):
    sim.assert_same(f"{FADES} {AROUND} {GONE}", f"{PANELS} --wait 940")


def test_fades_out(sim):
    """Halfway it's neither open nor gone."""
    halfway = f"{FADES} --touch 640,300,48,0"
    sim.assert_different(halfway, f"{FADES} --wait 48")
    sim.assert_different(halfway, f"{PANELS} --wait 368")


def test_closing_panel_gets_no_touches(sim):
    """A double tap on its button."""
    quick = "--touch 220,185,32,32"
    assert sim.actions(f"{FADES} {quick} {quick} {GONE}") == ["opener.done", *CLOSES]


def test_finger_on_a_closing_panel_does_not_press_what_is_under_it(sim):
    closing = f"{FADES} --touch 640,300,32,32"
    assert sim.actions(f"{closing} --touch 360,80,600,240") == CLOSES


def test_double_tap_does_not_open_it_again(sim):
    """On this page, the button in the panel is right on top of the one that opens it."""
    second_page = f"{PANELS} --swipe 430,650,130,650 --wait 400 --tap 360,360"
    quick = "--touch 360,360,32,32"
    assert sim.actions(f"{second_page} {quick} {quick} {GONE} --tap 80,640") == [
        'opener.done widget="second"',
        *(f'{action} widget="second"' for action in CLOSES),
        'macro.run id="lock" widget="lock-2"',
    ]


def test_closed_with_the_finger_on_it(sim):
    """Holding its button closes it. That touch is over, and the rest of it goes nowhere."""
    assert sim.actions(f"{FADES} --touch 220,185,1000,240") == ["opener.reset", *CLOSES]


def test_its_widget_works_as_soon_as_it_closes_by_itself(sim):
    """But not what's under the rest of the panel. It closes 10s after the tap that opened it."""
    closing = f"{FADES} --wait 9840"
    assert sim.actions(closing) == ["opener.closing"]
    assert sim.actions(f"{closing} --touch 360,80,32,240") == CLOSES
    assert sim.actions(f"{closing} --touch 80,80,32,240 {DONE}") == [
        "opener.closing",
        "opener.released",  # the tap on the widget
        "opener.closed",
        "opener.done",
        *CLOSES,
    ]


def test_closes_by_itself(sim):
    assert sim.actions(f"{FADES} --wait 9000 {MIC}") == []
    assert sim.actions(f"{FADES} --wait 10800 {MIC}") == [*CLOSES, RUN_MIC]


def test_stays_open_under_a_finger(sim):
    assert sim.actions(f"{FADES} --touch 400,185,12000,100") == []


def test_another_one_replaces_it(sim):
    """While the first one is closing."""
    actions = sim.actions(f"{FADES} --touch 640,300,32,32 --touch 640,640,80,240")
    assert actions == CLOSES
    sim.assert_same(
        f"{FADES} --touch 640,300,32,32 --touch 640,640,80,800",
        f"{PANELS} --wait 384 --touch 640,640,80,800",
    )


# --- The layout and the Mac ---------------------------------------------------------------------


@pytest.mark.parametrize("layout", [DEFAULT, EMPTY])
def test_new_layout_closes_it_at_once(sim, layout):
    assert sim.actions(f"{FADES} {layout}") == ["opener.closed"]
    sim.assert_same(f"{FADES} {layout} --wait 1500", f"{PANELS} --wait 320 {layout} --wait 1500")


def test_new_layout_while_it_is_closing(sim):
    assert sim.actions(f"{FADES} --touch 640,300,32,32 {EMPTY} --wait 500") == CLOSES


def test_new_layout_with_a_finger_in_it(sim):
    """The tap isn't over yet, and then it's on something else."""
    held = "--touch 220,185,100,0"
    assert sim.actions(f"{FADES} {held} {DEFAULT} --touch 220,185,200,240") == [
        "opener.reset",
        "opener.closed",
    ]


def test_new_layout_with_a_finger_around_it(sim):
    """The next touch is a normal one."""
    held = "--touch 640,300,100,0"
    actions = sim.actions(f"{CUTS} {held} {DEFAULT} --touch 640,300,100,240 --tap 80,640")
    assert actions == ["opener.closed", "volume.mute muted=true"]


def test_same_layout_leaves_it_open(sim):
    assert sim.actions(f"{FADES} {PANELS} --wait 100 {MIC}") == []


def test_swipe_while_it_closes(sim):
    """It's gone at once. It isn't on the page, so it doesn't move along with it."""
    swipe = "--drag 560,570,300,570,96,0,0"
    closing = f"--scene paused {FADES} --touch 640,570,16,16 {swipe}"
    sim.assert_same(closing, closing.replace("--tap 80,80", "--wait 320"))
    assert sim.actions(closing) == CLOSES


def test_gone_when_the_mac_is_back(sim):
    """There's no message for 5s, so the waiting screen shows. Then the Mac sends a layout again."""
    lost = f"--scene waiting {FADES} --wait 6000"
    assert sim.actions(lost) == ["opener.closed"]
    sim.assert_same(lost, "--scene waiting")
    assert sim.actions(f"{lost} {PANELS} --wait 100 {MIC}") == ["opener.closed", RUN_MIC]


def test_mac_goes_away_with_a_finger_on_it(sim):
    """It's not down for long enough yet to close the panel itself."""
    held = f"--scene waiting {PANELS} --wait 4620 --tap 80,80 --touch 220,185,2000,240"
    assert sim.actions(held) == ["opener.reset", "opener.closed"]


def test_none_opens_behind_the_waiting_screen(sim):
    """By a finger that was already down."""
    held = f"--scene waiting {PANELS} --wait 4900 --touch 80,80,600,100 --wait 1000"
    assert sim.actions(f"{held} {PANELS} --wait 100 {MIC}") == [RUN_MIC]


# --- Opened by a finger that's still down -------------------------------------------------------


def test_the_touch_that_opened_it_goes_on(sim):
    assert sim.actions(f"{PANELS} {HOLD},240") == ["opener.released"]


def test_drag_that_opened_it_does_not_turn_the_page(sim):
    drag = "--drag 80,80,500,80,300"
    assert sim.actions(f"{PANELS} {HOLD},0 {drag}") == ["opener.released"]
    assert sim.actions(f"{PANELS} {HOLD},0 {drag} {AROUND} {GONE} {LOCK}")[-1] == RUN_LOCK


def test_new_layout_with_the_finger_that_opened_it(sim):
    held = f"{PANELS} {HOLD},0"
    assert sim.actions(f"{held} {EMPTY} --touch 80,80,200,240") == ["opener.closed"]


# --- Memory -------------------------------------------------------------------------------------


@pytest.mark.parametrize("ending", [AROUND, EMPTY], ids=["closed", "removed"])
def test_leaves_nothing_behind(sim, ending):
    """The widget and its panel use as much memory after 10 rounds as after 2."""

    def memory_after(rounds: int) -> int:
        options = f"{FADES} {ending} --wait 200 " * rounds
        return int(*sim.printed("memory", f"--scene paused {options} {EMPTY} --wait 1000"))

    assert memory_after(10) == memory_after(2)
