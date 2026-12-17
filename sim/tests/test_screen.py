"""The screen as a whole: where the widgets are, and what happens when the layout changes."""

import json

import pytest
from simulator import DEFAULT, EMPTY, FEW, FLIPPED, REPO

TURNED = "--layout sim/layouts/turned.json"

SCENES = {
    "playing": "--scene playing",
    "waiting": "--scene waiting",
    "fonts": "--scene fonts",
    # Every widget somewhere else: the default layout, turned by 180 degrees
    "flipped": FLIPPED,
}


@pytest.mark.parametrize("name", SCENES)
def test_scene(sim, name):
    sim.save_scene(name, SCENES[name])


# --- Waiting for the Mac ------------------------------------------------------------------------


def test_helper_not_running_no_controls(sim):
    assert sim.actions("--scene waiting --tap 556,438 --tap 220,640") == []


def test_helper_not_running_no_volume_controls(sim):
    assert sim.actions("--scene waiting --drag 80,400,80,267,200 --tap 80,640") == []


def test_no_layout_yet_no_controls(sim):
    assert sim.actions("--scene no_layout --tap 556,438 --tap 220,640") == []


def test_no_layout_yet_still_waiting_for_the_mac(sim):
    sim.assert_same("--scene no_layout", "--scene waiting")


def test_data_that_came_before_the_layout(sim):
    sim.assert_same(
        f"--scene no_layout {DEFAULT} --wait 700", f"--scene playing {DEFAULT} --wait 700"
    )


def test_new_widgets_are_behind_the_waiting_screen(sim):
    """It shows after 5s without a message."""
    sim.assert_same(f"--scene waiting {FLIPPED} --wait 6000", "--scene waiting")


# --- Another layout -----------------------------------------------------------------------------


def test_flipped_and_back(sim):
    assert sim.actions(f"{FLIPPED} --wait 100 {DEFAULT} --tap 556,438") == ["spotify.play_pause"]


def test_few_widgets_they_work(sim):
    assert sim.actions(f"{FEW} --tap 486,228 --tap 360,570") == [
        "spotify.play_pause",
        'macro.run id="lock"',
    ]


def test_few_widgets_nothing_where_the_others_used_to_be(sim):
    assert sim.actions(f"{FEW} --tap 556,438 --tap 290,420 --tap 640,640") == []


def test_few_widgets_no_touches_for_the_removed_ones(sim):
    rail = "--drag 80,400,80,267,200"
    buttons = "--tap 80,640 --tap 220,640 --tap 360,640 --tap 500,640"
    assert sim.actions(f"{FEW} {rail} {buttons}") == []


def test_unknown_widgets_are_skipped(sim):
    taps = "--tap 150,115 --tap 360,80 --tap 360,640 --tap 640,80"
    assert sim.actions(f"--layout sim/layouts/unknown.json {taps}") == ['macro.run id="lock"']


def test_widgets_that_are_removed_and_added_again_are_up_to_date(sim):
    """In between two of the updates that the Mac sends every second, so those can't be what helps.
    But long enough for the clock's digits to roll in. The music is paused, because a new player
    moves its seek bar at other moments than the old one."""
    start = "--scene macros_on --tap 556,438 --wait 1080"
    sim.assert_same(
        f"{start} {EMPTY} {DEFAULT} --wait 700", f"{start} {DEFAULT} {DEFAULT} --wait 700"
    )


def test_a_button_that_only_moves_is_not_built_again(sim):
    """A new one would still be changing color."""
    sim.assert_same(
        f"--scene macros_on {FLIPPED} {DEFAULT} --wait 32",
        f"--scene macros_on {DEFAULT} {DEFAULT} --wait 32",
    )


def test_the_rotation_is_passed_on_once(sim):
    """The UI only passes it on, and stays upright itself: touches stay the same."""
    options = f"{DEFAULT} {TURNED} {DEFAULT} --tap 556,438"
    assert sim.printed("rotation", options) == ["90"]
    assert sim.actions(options) == ["spotify.play_pause"]


def test_the_fps_counter_is_passed_on(sim, tmp_path):
    """Also when nothing else is different. Without the field, it stays as it is."""
    layout = json.loads((REPO / "host/sidebox_host/default_layout.json").read_text())
    options = DEFAULT
    for show in (True, False):
        file = tmp_path / f"{show}.json"
        file.write_text(json.dumps(layout | {"show_fps": show}))
        options += f" --layout {file} {DEFAULT}"
    assert sim.printed("show_fps", options) == ["true", "false"]


# --- The layout changes while a finger is down --------------------------------------------------
# It never lifts in between: UP_MS is 0


def test_held_button_moves_away_no_click(sim):
    assert sim.actions(
        f"--touch 556,438,200,0 {FLIPPED} --touch 556,438,200,240 --tap 416,368"
    ) == ["spotify.play_pause"]


def test_held_button_moves_away_not_pressed_anymore(sim):
    """With the finger still down."""
    sim.assert_same(
        f"--touch 556,438,200,0 {FLIPPED} --touch 556,438,400,0",
        f"--wait 200 {FLIPPED} --wait 400",
    )


def test_held_button_becomes_another_widget_no_touch_for_that_one(sim):
    assert sim.actions(f"--touch 640,640,200,0 {FLIPPED} --drag 640,640,640,500,200") == []


def test_held_button_moves_under_the_finger_again_no_click(sim):
    assert sim.actions(f"--touch 556,438,200,0 {FLIPPED} --drag 556,438,416,368,200") == []


def test_held_art_moves_away_no_tap_and_no_skip(sim):
    assert sim.actions(f"--touch 290,360,200,0 {FLIPPED} --swipe 290,360,80,360") == []


def test_held_button_is_removed_no_click(sim):
    """Also not once it's back."""
    hold = "--touch 220,640,200,0"
    assert sim.actions(
        f"{hold} {EMPTY} {hold} {DEFAULT} --touch 220,640,200,240 --tap 220,640"
    ) == ['macro.run id="mic" on=true']


def test_held_rail_moves_away_the_drag_ends_there(sim):
    assert sim.actions(f"--drag 80,400,80,267,0,200,0 {FLIPPED} --drag 80,267,80,100,200") == [
        "volume.set level=87"
    ]


def test_held_rail_is_removed_the_drag_ends_there(sim):
    """Also once it's back."""
    gone = f"{EMPTY} --drag 80,267,80,200,0,0,0"
    back = f"{DEFAULT} --drag 80,200,80,100,200"
    assert sim.actions(f"--drag 80,400,80,267,0,200,0 {gone} {back}") == ["volume.set level=87"]


def test_the_same_layout_again_changes_nothing_for_the_finger(sim):
    assert sim.actions(f"--touch 556,438,200,0 {DEFAULT} --touch 556,438,200,240") == [
        "spotify.play_pause"
    ]
