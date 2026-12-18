"""The player: scenes, touches and copies."""

import pytest
from PIL import Image
from simulator import DEFAULT, FEW, FLIPPED, pair, swapped_pair

PLAYERS = pair("player")
PLAYERS_SWAPPED = swapped_pair("player")
NO_PLAYER = "--layout widgets/player/layouts/no-player.json"  # the default one, without it
ONE_OF_TWO = "--layout widgets/player/layouts/one-of-two.json"  # the first one of PLAYERS

SCENES = {
    "paused": "--scene paused",
    "seeking": "--drag 366,521,509,521,240,300,0",
    "long": "--scene long",
    "idle": "--scene idle",
    "no_access": "--scene no_access",
    # Play/pause held down
    "pressed": "--touch 556,438,200,0",
    # The play icon is popping in, the art is dimming
    "pausing": "--touch 556,438,80,80",
    # The new track is coming in from the right
    "next": "--touch 656,438,80,64",
    # The new track is coming in from the left
    "prev": "--tap 656,438 --touch 456,438,80,64",
    # Nothing playing, and play was tapped: the Mac is opening Spotify
    "opening": "--scene idle --tap 556,438",
    # The track ended on its own: like next, but no button moves
    "ending": "--scene ending --wait 364",
}


@pytest.mark.parametrize("name", SCENES)
def test_scene(sim, name):
    sim.save_scene(name, SCENES[name])


# --- The buttons --------------------------------------------------------------------------------


def test_play_pause(sim):
    assert sim.actions("--tap 556,438") == ["spotify.play_pause"]


def test_edge_of_a_button(sim):
    assert sim.actions("--touch 601,438,200,240") == ["spotify.play_pause"]


def test_second_tap_while_the_button_springs_back(sim):
    assert sim.actions("--touch 556,438,48,48 --touch 556,438,48,240") == [
        "spotify.play_pause",
        "spotify.play_pause",
    ]


def test_prev_and_next(sim):
    assert sim.actions("--tap 456,438 --tap 656,438") == ["spotify.prev", "spotify.next"]


def test_next_again_right_away(sim):
    assert sim.actions("--touch 656,438,48,48 --touch 656,438,48,240") == [
        "spotify.next",
        "spotify.next",
    ]


def test_drag_off_a_button_cancels(sim):
    assert sim.actions("--swipe 556,438,556,330") == []


def test_drag_off_a_button_and_back(sim):
    assert sim.actions("--drag 556,438,556,330,200,0,0 --drag 556,330,556,438,200") == [
        "spotify.play_pause"
    ]


def test_small_wobble_off_the_edge_of_a_button_is_a_tap(sim):
    assert sim.actions("--swipe 556,483,556,498") == ["spotify.play_pause"]


def test_drag_from_one_button_to_the_next(sim):
    assert sim.actions("--swipe 556,438,656,438") == []


def test_drag_from_a_button_onto_the_art(sim):
    assert sim.actions("--swipe 556,438,290,360") == []


# --- The art ------------------------------------------------------------------------------------


def test_tap_on_the_art(sim):
    assert sim.actions("--tap 290,360") == ["spotify.play_pause"]


def test_swipe_the_art_left(sim):
    assert sim.actions("--swipe 400,360,180,360") == ["spotify.next"]


def test_swipe_the_art_right(sim):
    assert sim.actions("--swipe 180,360,400,360") == ["spotify.prev"]


def test_small_wobble_on_the_art_is_a_tap(sim):
    assert sim.actions("--swipe 290,360,319,364") == ["spotify.play_pause"]


def test_short_drag_on_the_art_is_a_skip(sim):
    assert sim.actions("--swipe 290,360,259,364") == ["spotify.next"]


def test_swipe_that_ends_off_the_art(sim):
    assert sim.actions("--swipe 180,360,20,360") == ["spotify.next"]


def test_drag_off_the_art_but_not_sideways(sim):
    assert sim.actions("--swipe 290,360,290,560") == []


def test_tap_on_the_edge_of_the_art_while_the_title_slides_in_over_it(sim):
    assert sim.actions("--tap 656,438 --touch 456,438,80,32 --touch 412,300,16,240") == [
        "spotify.next",
        "spotify.prev",
        "spotify.play_pause",
    ]


def test_tap_on_the_title_does_nothing(sim):
    assert sim.actions("--tap 500,250") == []


# --- Seeking -----------------------------------------------------------------------------------


def test_seek_only_on_release(sim):
    held = "--drag 260,521,563,521,240,1200,0"
    assert sim.actions(held) == []
    assert sim.actions(f"{held} --drag 563,521,430,540,160") == ["spotify.seek position_ms=110500"]


def test_seek_preview_stays_under_the_finger_across_polls(sim):
    sim.assert_same("--drag 260,521,563,521,240,300,0", "--drag 260,521,563,521,240,2300,0")


def test_seek_while_paused(sim):
    seek = "--scene paused --swipe 600,547,297,521"
    assert sim.actions(seek) == ["spotify.seek position_ms=55250"]
    sim.assert_same(seek, f"{seek} --wait 2000")
    sim.assert_different(seek, "--scene paused")


def test_seek_ignores_taps_and_wobbles(sim):
    assert sim.actions("--tap 260,521 --swipe 424,521,429,490") == []
    assert sim.actions("--swipe 424,521,430,521") == ["spotify.seek position_ms=110500"]


def test_seek_past_both_ends(sim):
    assert sim.actions("--scene paused --swipe 300,521,5,521 --swipe 500,521,717,521") == [
        "spotify.seek position_ms=0",
        "spotify.seek position_ms=221000",
    ]


@pytest.mark.parametrize("scene", ["idle", "no_access", "ending"])
def test_seek_needs_the_same_song_until_release(sim, scene):
    assert sim.actions(f"--scene {scene} --drag 280,521,560,521,600") == []


def test_moving_the_player_cancels_a_seek(sim):
    moved = f"--scene paused --drag 280,521,560,521,200,240,0 {FLIPPED} --wait 500"
    assert sim.actions(moved) == []
    sim.assert_same(moved, f"--scene paused {FLIPPED} --wait 500")


def test_flipped_seek(sim):
    assert sim.actions(f"{FLIPPED} --swipe 500,451,290,451") == ["spotify.seek position_ms=110500"]


def test_seek_on_either_player_moves_both(sim):
    first = f"--scene paused {PLAYERS} --swipe 120,311,290,311"
    second = f"--scene paused {PLAYERS} --swipe 500,661,430,661"
    assert sim.actions(first) == ["spotify.seek position_ms=110500"]
    assert sim.actions(second) == ['spotify.seek position_ms=110500 widget="player-2"']
    sim.assert_same(first, second)


# --- Nothing playing, or no access --------------------------------------------------------------


def test_nothing_playing_play_button(sim):
    assert sim.actions("--scene idle --tap 556,438") == ["spotify.play_pause"]


def test_nothing_playing_tap_on_the_empty_art(sim):
    assert sim.actions("--scene idle --tap 290,360") == ["spotify.play_pause"]


def test_nothing_playing_a_second_tap_calls_it_off(sim):
    assert sim.actions("--scene idle --tap 556,438 --tap 556,438 --wait 2000") == [
        "spotify.play_pause",
        "spotify.play_pause",
    ]


def test_nothing_playing_calling_it_off_leaves_the_empty_player(sim):
    sim.assert_same("--scene idle --tap 556,438 --tap 556,438 --wait 2000", "--scene idle")


def test_nothing_playing_no_skipping(sim):
    options = "--scene idle --tap 456,438 --tap 656,438 --swipe 400,360,180,360"
    assert sim.actions(options) == []


def test_nothing_playing_skipping_works_once_spotify_plays(sim):
    assert sim.actions("--scene idle --tap 556,438 --wait 1500 --tap 656,438") == [
        "spotify.play_pause",
        "spotify.next",
    ]


def test_no_access_to_spotify_no_controls(sim):
    taps = "--tap 556,438 --tap 290,360 --tap 656,438"
    assert sim.actions(f"--scene no_access {taps} --swipe 400,360,180,360") == []


# --- Somewhere else, and two of them ------------------------------------------------------------


def test_flipped_buttons(sim):
    assert sim.actions(f"{FLIPPED} --tap 316,368 --tap 416,368 --tap 516,368") == [
        "spotify.prev",
        "spotify.play_pause",
        "spotify.next",
    ]


def test_flipped_tap_and_swipe_on_the_art(sim):
    assert sim.actions(f"{FLIPPED} --tap 150,290 --swipe 260,290,40,290") == [
        "spotify.play_pause",
        "spotify.next",
    ]


def test_two_players_the_buttons_of_both_work(sim):
    first = "--tap 316,228 --tap 416,228 --tap 516,228"
    second = "--tap 456,578 --tap 556,578 --tap 656,578"
    assert sim.actions(f"{PLAYERS} {first} {second}") == [
        "spotify.prev",
        "spotify.play_pause",
        "spotify.next",
        'spotify.prev widget="player-2"',
        'spotify.play_pause widget="player-2"',
        'spotify.next widget="player-2"',
    ]


def test_two_players_tap_and_swipe_on_the_art_of_both(sim):
    first = "--tap 150,150 --swipe 250,150,100,150"
    second = "--tap 290,500 --swipe 240,500,390,500"
    assert sim.actions(f"{PLAYERS} {first} {second}") == [
        "spotify.play_pause",
        "spotify.next",
        'spotify.play_pause widget="player-2"',
        'spotify.prev widget="player-2"',
    ]


def test_two_players_show_the_same(sim):
    """While a new track is sliding in and its art fades in."""
    sim.assert_same(
        f"--scene ending {PLAYERS} --wait 432 {PLAYERS_SWAPPED} --wait 32",
        f"--scene ending {PLAYERS} --wait 432 {PLAYERS} --wait 32",
    )


def test_two_players_stay_in_step(sim):
    sim.assert_same(
        f"{PLAYERS} --tap 416,228 --wait 2000",
        f"{PLAYERS} --tap 556,578 --wait 2000",
    )


def test_a_new_player_does_not_make_the_other_one_fade_its_art_in_again(sim):
    """The Mac sends the art again, to both. With the second one gone, only the first can look
    different."""
    sim.assert_same(
        f"--scene paused {FEW} --wait 400 {PLAYERS} --wait 48 {FEW} --wait 32",
        f"--scene paused {FEW} --wait 400 {FEW} --wait 48 {FEW} --wait 32",
    )


# --- The art behind everything ------------------------------------------------------------------

SCREEN = (8, 8, 8)  # #07080b, the color without art, on the 16-bit panel


def corner(sim, options: str) -> tuple[int, int, int]:
    """What's behind the widgets in the bottom left corner, which none of these layouts covers."""
    return Image.open(sim.screenshot(options)).convert("RGB").getpixel((8, 712))


def test_art_behind_everything(sim):
    assert corner(sim, "") != SCREEN


def test_art_also_while_paused(sim):
    assert corner(sim, "--scene paused") != SCREEN


def test_no_art_while_nothing_is_loaded(sim):
    assert corner(sim, "--scene idle") == SCREEN


def test_no_art_without_a_player(sim):
    assert corner(sim, f"{NO_PLAYER}") == SCREEN


def test_art_stays_while_one_of_two_players_is_left(sim):
    assert corner(sim, f"{PLAYERS} --wait 100 {ONE_OF_TWO}") != SCREEN


def test_art_goes_with_the_last_player(sim):
    """As if there never was any."""
    sim.assert_same(
        f"{PLAYERS} --wait 100 {ONE_OF_TWO} --wait 100 {NO_PLAYER}",
        f"--scene idle {PLAYERS} --wait 100 {ONE_OF_TWO} --wait 100 {NO_PLAYER}",
    )


def test_art_comes_back_with_a_player(sim):
    assert corner(sim, f"{NO_PLAYER} --wait 100 {DEFAULT}") != SCREEN
