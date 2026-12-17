"""The volume rail and the mute button: scenes, touches and copies.

The rail is 532px tall, and the fake Mac starts at 62.
"""

import pytest
from simulator import DEFAULT, EMPTY, FLIPPED, pair, swapped_pair

MUTES = pair("mute")
RAIL = "--layout widgets/volume/layouts/rail.json"
RAILS = pair("rail")  # the same one, and another
RAILS_SWAPPED = swapped_pair("rail")

SCENES = {
    "muted": "--scene muted",
    "no_volume": "--scene no_volume",
    # Held, up by a quarter
    "dragging": "--drag 80,400,80,267,200,400,0",
}


@pytest.mark.parametrize("name", SCENES)
def test_scene(sim, name):
    sim.save_scene(name, SCENES[name])


# --- Touches ------------------------------------------------------------------------------------


def test_tap_on_the_rail_does_nothing(sim):
    assert sim.actions("--tap 80,300") == []


def test_drag_up_a_quarter_of_the_rail(sim):
    assert sim.actions("--drag 80,400,80,267,0") == ["volume.set level=87"]


def test_drag_down_a_quarter_left_of_the_rail(sim):
    assert sim.actions("--drag 8,267,8,400,0") == ["volume.set level=37"]


def test_drag_past_the_top_of_the_rail(sim):
    assert sim.actions("--drag 80,560,80,10,0") == ["volume.set level=100"]


def test_drag_from_mute_onto_the_rail(sim):
    assert sim.actions("--swipe 80,640,80,400") == []


def test_mute(sim):
    assert sim.actions("--tap 80,640") == ["volume.mute muted=true"]


def test_mute_again_right_away(sim):
    assert sim.actions("--touch 80,640,48,48 --touch 80,640,48,240") == [
        "volume.mute muted=true",
        "volume.mute muted=false",
    ]


def test_muted_tap_on_the_rail_does_nothing(sim):
    assert sim.actions("--scene muted --tap 80,300 --tap 80,640") == ["volume.mute muted=false"]


def test_muted_moving_the_level_unmutes(sim):
    assert sim.actions("--scene muted --drag 80,400,80,267,0 --tap 80,640") == [
        "volume.set level=87",
        "volume.mute muted=true",
    ]


def test_no_volume_control_no_volume_controls(sim):
    assert sim.actions("--scene no_volume --drag 80,400,80,267,200 --tap 80,640") == []


@pytest.mark.parametrize(
    ("options", "level"),
    [
        ("--drag 80,100,80,366,1000", 12),
        # What changes on the Mac doesn't move a held rail
        ("--scene volume_keys --drag 80,400,80,267,1000", 87),
    ],
)
def test_slow_drag_is_throttled(sim, options, level):
    """1s is ~60 touch samples, but only ~10 updates. The last one is where the finger let go."""
    actions = sim.actions(options)
    assert 5 <= len(actions) <= 14
    assert actions[-1] == f"volume.set level={level}"


def test_flipped(sim):
    assert sim.actions(f"{FLIPPED} --drag 640,500,640,367,0 --tap 640,80") == [
        "volume.set level=87",
        "volume.mute muted=true",
    ]


# --- No volume control --------------------------------------------------------------------------


def test_no_volume_control_looks_the_same_whatever_it_was_before(sim):
    sim.assert_same("--scene switch_output --wait 1300", "--scene no_volume --wait 1300")


def test_no_volume_control_the_rail_is_empty_but_it_does_not_look_silent(sim):
    silent = "--drag 80,10,80,560,0 --wait 1000"
    sim.assert_same(f"--scene no_volume {silent} {RAIL}", f"{silent} {RAIL}")
    sim.assert_different(f"--scene no_volume {silent}", silent)


def test_volume_control_is_back(sim):
    sim.assert_same("--scene switch_output --wait 2600", "--scene muted --wait 2600")


# --- Two of them --------------------------------------------------------------------------------


def test_two_mute_buttons_know_what_the_other_did(sim):
    assert sim.actions(f"{MUTES} --tap 640,640 --tap 80,80") == [
        'volume.mute muted=true widget="mute-2"',
        "volume.mute muted=false",
    ]


def test_two_rails_go_on_from_where_the_other_one_left_off(sim):
    assert sim.actions(f"{RAILS} --drag 80,400,80,267,0 --drag 640,400,640,533,0") == [
        "volume.set level=87",
        'volume.set level=62 widget="rail-2"',
    ]


def test_two_rails_show_the_same(sim):
    """While the fill is easing."""
    sim.assert_same(
        f"--scene volume_keys {RAILS} --wait 432 {RAILS_SWAPPED} --wait 32",
        f"--scene volume_keys {RAILS} --wait 432 {RAILS} --wait 32",
    )


def test_two_rails_the_other_one_follows_the_finger(sim):
    """Without the rail that's dragged, so that only the other one can look different."""
    sim.assert_same(
        f"{RAILS} --drag 640,400,640,267,200,0,0 {RAIL} --wait 32",
        f"{RAILS} --drag 640,400,640,267,200,0,0 {RAIL} --wait 1000",
    )


# --- The layout changes -------------------------------------------------------------------------


def test_rails_that_come_back_are_up_to_date(sim):
    """The volume keeps changing while they're gone. After that a finger on the rail keeps it as it
    is, so what it shows is from when it came back."""
    sim.assert_same(
        f"--scene volume_keys {RAILS} {EMPTY} --wait 1000 {RAILS} --touch 80,300,400,0",
        f"--scene volume_keys {RAILS} {RAILS} --wait 1000 {RAILS} --touch 80,300,400,0",
    )


def test_mute_buttons_that_come_back_are_up_to_date(sim):
    sim.assert_same(
        f"--scene volume_keys {MUTES} --wait 48 {EMPTY} --wait 1000 {MUTES} --wait 1000",
        f"--scene volume_keys {MUTES} --wait 48 {MUTES} --wait 1000 {MUTES} --wait 1000",
    )


def test_a_rail_follows_the_mac_without_a_mute_button(sim):
    """The second run has both until shortly before the end."""
    sim.assert_same(
        f"--scene volume_keys {RAIL} --wait 1000 {RAIL} --wait 48",
        f"--scene volume_keys {DEFAULT} --wait 1000 {RAIL} --wait 48",
    )


def test_a_mute_button_follows_the_mac_without_a_rail(sim):
    """The same."""
    sim.assert_same(
        f"--scene volume_keys {MUTES} --wait 1000 {MUTES} --wait 700",
        f"--scene volume_keys {DEFAULT} --wait 1000 {MUTES} --wait 700",
    )


def test_a_dropped_drag_does_not_leave_the_rail_held(sim):
    drag = "--scene volume_keys --drag 80,400,80,267,0,200,0"
    sim.assert_same(
        f"{drag} {FLIPPED} --wait 1000 {DEFAULT} --wait 1000",
        f"{drag} {DEFAULT} --wait 1000 {DEFAULT} --wait 1000",
    )


def test_a_rail_that_is_removed_during_a_drag_does_not_leave_the_next_one_held(sim):
    drag = f"--scene volume_keys {RAILS} --drag 80,400,80,267,0,200,0"
    sim.assert_same(
        f"{drag} {EMPTY} --wait 1000 {RAILS} --wait 1000",
        f"{drag} {RAILS} --wait 1000 {RAILS} --wait 1000",
    )


def test_a_rail_that_is_built_right_after_a_drag_shows_where_it_ended(sim):
    """While what the Mac says is still ignored."""
    drag = f"{RAILS} --drag 80,400,80,267,0,200,0 {EMPTY} {RAILS}"
    sim.assert_same(f"{drag} --wait 32", f"{drag} --wait 1000")
