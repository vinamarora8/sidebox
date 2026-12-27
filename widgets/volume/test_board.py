"""The volume rail, the mute button and the volume button: scenes, touches and copies.

The rail is 532px tall, the volume button's slider is 392px, and the fake Mac starts at 62.
"""

import pytest
from simulator import DEFAULT, EMPTY, FLIPPED, pair, swapped_pair

MUTES = pair("mute")
RAIL = "--layout widgets/volume/layouts/rail.json"
RAILS = pair("rail")  # the same one, and another
RAILS_SWAPPED = swapped_pair("rail")

# Volume buttons in the bottom left corner, in the middle and in the top right corner, and one on
# the next page. The sliders of the first three cover a macro.
BUTTONS = "--layout widgets/volume/layouts/buttons.json"
HOLD = "--touch 80,640,500"  # long enough to open the slider, with the finger still down
OPEN = f"{BUTTONS} {HOLD},100"
MIC = "--tap 80,430"  # under the first slider
LOCK = "--tap 640,220"  # far away from it
RUN_MIC = 'macro.run id="mic" on=true'
RUN_LOCK = 'macro.run id="lock"'
MUTE = "volume.mute muted=true"
CLOSING = "--drag 80,640,80,534,0,0,750"  # up to 87, and the slider has just started to close

SCENES = {
    "muted": "--scene muted",
    "no_volume": "--scene no_volume",
    # Held, up by a quarter
    "dragging": "--drag 80,400,80,267,200,400,0",
    "volume_button": f"{BUTTONS} --wait 300",
    "volume_button_muted": f"{BUTTONS} --scene muted --wait 300",
    "volume_button_no_volume": f"{BUTTONS} --scene no_volume --wait 300",
    "volume_slider_opening": f"{BUTTONS} --touch 80,640,448,0",
    "volume_slider": f"{BUTTONS} {HOLD},500",
    "volume_slider_low": f"{OPEN} --drag 80,310,80,506,0,300",
    "volume_slider_muted": f"{BUTTONS} --scene muted {HOLD},500",
    "volume_slider_in_the_middle": f"{BUTTONS} --touch 360,360,500,500",
    "volume_slider_at_the_top": f"{BUTTONS} --touch 640,80,500,500",
    "volume_slider_grabbed_again": f"{BUTTONS} {CLOSING} --drag 80,640,80,627,32,0,0",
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


# --- Volume button ------------------------------------------------------------------------------


def test_button_mutes(sim):
    assert sim.actions(f"{BUTTONS} --touch 80,640,48,48 --touch 80,640,48,240") == [
        MUTE,
        "volume.mute muted=false",
    ]


def test_button_small_wobble_is_a_tap(sim):
    assert sim.actions(f"{BUTTONS} --swipe 80,640,86,647") == [MUTE]


@pytest.mark.parametrize(("y", "level"), [(534, 87), (680, 54)], ids=["up", "down"])
def test_button_drag(sim, y, level):
    """The first 8px only tell that it's a drag."""
    assert sim.actions(f"{BUTTONS} --drag 80,640,80,{y},0") == [f"volume.set level={level}"]


def test_button_moving_the_level_unmutes(sim):
    drag = "--scene muted --drag 80,640,80,534,0,0,1100"
    assert sim.actions(f"{BUTTONS} {drag} --tap 80,640") == ["volume.set level=87", MUTE]


def test_button_drag_off_sideways_cancels(sim):
    """On a single page, where that's no swipe."""
    held = f"{pair('volume')} --drag 640,640,500,640,100,600,300"
    assert sim.actions(held) == []
    sim.assert_same(f"{held} --wait 500", f"{pair('volume')} --wait 1500")


def test_button_slow_drag_is_throttled(sim):
    actions = sim.actions(f"{BUTTONS} --drag 80,640,80,436,1000")
    assert 5 <= len(actions) <= 14
    assert actions[-1] == "volume.set level=100"


def test_holding_the_button_opens_the_slider(sim):
    """That doesn't mute, but a tap anywhere on the slider does."""
    assert sim.actions(OPEN) == []
    assert sim.actions(f"{OPEN} {MIC}") == [MUTE]


def test_holding_the_slider_does_nothing(sim):
    assert sim.actions(f"{OPEN} --touch 80,430,500,100") == []


def test_slider_drag_from_its_other_end(sim):
    assert sim.actions(f"{OPEN} --drag 80,350,80,554,0") == ["volume.set level=12"]


@pytest.mark.parametrize(
    ("open_it", "over", "name"),
    [
        ("--touch 640,80,500,100", "640,220", "top"),
        ("--touch 360,360,500,100", "360,220", "middle"),
        ("--touch 360,360,500,100", "360,500", "middle"),
    ],
    ids=["down", "both_ways_up", "both_ways_down"],
)
def test_slider_opens_to_where_there_is_room(sim, open_it, over, name):
    """And up is always louder."""
    x, y = over.split(",")
    drag = f"--drag {over},{x},{int(y) - 106},0"
    assert sim.actions(f"{BUTTONS} {open_it} --tap {over} {drag}") == [
        f'{MUTE} widget="{name}"',
        f'volume.set level=87 widget="{name}"',
    ]


# --- The slider closes --------------------------------------------------------------------------


def test_slider_closes_soon_after_a_drag_in_one_go(sim):
    drag = f"{BUTTONS} --drag 80,640,80,534,0,0"
    assert sim.actions(f"{drag},600 {MIC}") == ["volume.set level=87", MUTE]
    assert sim.actions(f"{drag},1100 {MIC}") == ["volume.set level=87", RUN_MIC]


def test_slider_closes_later_if_it_was_held(sim):
    assert sim.actions(f"{BUTTONS} {HOLD},2300 {MIC}") == [MUTE]
    assert sim.actions(f"{BUTTONS} {HOLD},2900 {MIC}") == [RUN_MIC]


def test_slider_stays_after_a_drag_that_ran_out_of_screen(sim):
    """To grab it again further up: there are only 79px below the finger."""
    drag = f"{BUTTONS} --drag 80,640,80,719,0,0"
    assert sim.actions(f"{drag},1100 {MIC}") == ["volume.set level=44", MUTE]
    assert sim.actions(f"{drag},2900 {MIC}") == ["volume.set level=44", RUN_MIC]


def test_touch_around_the_slider_only_closes_it(sim):
    assert sim.actions(f"{OPEN} {LOCK}") == []
    assert sim.actions(f"{OPEN} {LOCK} {LOCK} --wait 200 {MIC}") == [RUN_LOCK, RUN_MIC]


def test_closed_slider_leaves_nothing_on_the_screen(sim):
    sim.assert_same(f"{OPEN} {LOCK} --wait 1000", f"{BUTTONS} --wait 1900")


def test_slider_that_is_opened_again(sim):
    """The one that closes in between looks no different."""
    again = f"{OPEN} {LOCK} --wait 500 {HOLD},500"
    sim.assert_same(again, f"{BUTTONS} --wait 1400 {HOLD},500")


def test_button_can_be_grabbed_while_its_slider_closes(sim):
    """The level goes on from where it was."""
    again = f"{BUTTONS} {CLOSING} --drag 80,600,80,706,0"
    assert sim.actions(again) == ["volume.set level=87", "volume.set level=62"]
    sim.assert_same(f"{again},500,0", f"{BUTTONS} --wait 780 {HOLD},500")


def test_button_can_be_tapped_while_its_slider_closes(sim):
    assert sim.actions(f"{BUTTONS} {CLOSING} --tap 80,640") == ["volume.set level=87", MUTE]


# --- Swiping between pages ----------------------------------------------------------------------

TO_SECOND = "--swipe 400,640,100,640 --wait 400"


def test_swipe_from_the_button_does_not_press_it(sim):
    swipe = "--drag 120,640,10,640,50,0,600"  # a flick
    assert sim.actions(f"{BUTTONS} {swipe} --tap 360,640") == [f'{MUTE} widget="second"']


def test_slider_on_another_page(sim):
    drag = f"{BUTTONS} {TO_SECOND} --drag 360,640,360,534,0"
    assert sim.actions(drag) == ['volume.set level=87 widget="second"']


@pytest.mark.parametrize(
    "swipe",
    [
        f"{HOLD},0 --drag 80,640,480,640,200,0,300",  # with the finger that opened it
        f"{HOLD},100 --drag 120,430,0,430,50,0,300",
        f"{HOLD},100 --drag 500,640,200,640,100,0,300",
    ],
    ids=["same_touch", "on_it", "around_it"],
)
def test_swipe_with_the_slider_open_stays_on_the_page(sim, swipe):
    assert sim.actions(f"{BUTTONS} {swipe} --wait 2800 {LOCK}") == [RUN_LOCK]


# --- No volume control --------------------------------------------------------------------------


def test_no_volume_control_looks_the_same_whatever_it_was_before(sim):
    sim.assert_same("--scene switch_output --wait 1300", "--scene no_volume --wait 1300")


def test_no_volume_control_the_rail_is_empty_but_it_does_not_look_silent(sim):
    silent = "--drag 80,10,80,560,0 --wait 1000"
    sim.assert_same(f"--scene no_volume {silent} {RAIL}", f"{silent} {RAIL}")
    sim.assert_different(f"--scene no_volume {silent}", silent)


def test_no_volume_control_no_volume_button(sim):
    touches = "--tap 80,640 --drag 80,640,80,534,200"
    assert sim.actions(f"{BUTTONS} --scene no_volume {touches} {HOLD},100 {MIC}") == [RUN_MIC]


def test_slider_closes_without_a_volume_control(sim):
    """Before it would by itself. That's once the finger is up, and the Mac says so again."""
    lost = f"{BUTTONS} --scene switch_output {HOLD}"
    assert sim.actions(f"{lost},200 {MIC}") == ["volume.mute muted=false"]
    assert sim.actions(f"{lost},1200 {MIC}") == [RUN_MIC]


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


def test_two_volume_buttons(sim):
    """They have one volume, but each has its own slider."""
    buttons = pair("volume")
    drags = "--drag 640,640,640,534,0,0,1100 --drag 80,80,80,186,0"
    assert sim.actions(f"{buttons} {drags}") == [
        'volume.set level=87 widget="volume-2"',
        "volume.set level=62",
    ]


def test_the_others_follow_the_slider(sim):
    """A quarter up on either. The rail is 532px tall."""
    sim.assert_same(
        f"{BUTTONS} --drag 80,640,80,534,0,0,2000",
        f"{BUTTONS} --drag 220,400,220,267,0,0,2000",
    )


def test_a_volume_button_that_is_built_while_muted(sim):
    sim.assert_same(
        f"--scene muted {MUTES} --wait 300 {BUTTONS} --wait 500",
        f"--scene muted {BUTTONS} --wait 800",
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


def test_a_dropped_drag_on_a_volume_button(sim):
    """It ends at the level it had, and the slider is gone."""
    drag = f"{BUTTONS} --drag 80,640,80,534,0,200,0"
    assert sim.actions(f"{drag} {DEFAULT} --drag 80,534,80,300,200 --tap 220,640") == [
        "volume.set level=87",
        RUN_MIC,
    ]
    sim.assert_same(
        f"{drag} {RAIL} --wait 1500", f"--drag 80,400,80,267,0,200,0 {RAIL} --wait 1500"
    )


def test_a_held_volume_button_that_moves_away(sim):
    """It doesn't open or mute anymore, with the finger still down."""
    held = f"{BUTTONS} --touch 80,640,200,0 {pair('volume')} --touch 80,640,600,100"
    assert sim.actions(held) == []
    sim.assert_same(f"{held} --wait 500", f"{pair('volume')} --wait 1400")


def test_the_mac_goes_away_during_a_drag(sim):
    """The slider goes with it. The finger that opened it does nothing from then on."""
    drag = f"{BUTTONS} --scene waiting --drag 80,640,80,534,0"
    assert sim.actions(f"{drag},6000,0 --drag 80,534,80,400,200") == ["volume.set level=87"]


@pytest.mark.parametrize("ending", [LOCK, EMPTY], ids=["closed", "removed"])
def test_slider_leaves_no_memory_behind(sim, ending):
    def memory_after(rounds: int) -> int:
        options = f"{OPEN} {ending} --wait 300 " * rounds
        return int(*sim.printed("memory", f"{options} {EMPTY} --wait 1000"))

    assert memory_after(8) == memory_after(2)
