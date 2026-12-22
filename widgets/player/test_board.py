"""The player: scenes, touches and copies."""

import pytest
from PIL import Image
from simulator import DEFAULT, FEW, FLIPPED, pair, swapped_pair

PLAYERS = pair("player")  # both with everything that can be turned on
PLAYERS_SWAPPED = swapped_pair("player")
NO_PLAYER = "--layout widgets/player/layouts/no-player.json"  # the default one, without it
ONE_OF_TWO = "--layout widgets/player/layouts/one-of-two.json"  # the first one of PLAYERS
# Alone, with its heart turned on (`show_like`)
LIKE = "--layout widgets/player/layouts/like.json"  # where it is in the default layout
LOW = "--layout widgets/player/layouts/low.json"  # in the bottom left corner
HIGH = "--layout widgets/player/layouts/flipped.json"  # where it is in FLIPPED, also with its art
ONE_HEART = "--layout widgets/player/layouts/one_heart.json"  # like PLAYERS, but player-2 has none
# Alone, and its art can be tapped and swiped (`art_controls`)
ART = "--layout widgets/player/layouts/art_controls.json"  # where it is in the default layout
ONE_ART = "--layout widgets/player/layouts/one_art.json"  # like PLAYERS, but not on player-2's
ONE_ART_PAGES = "--layout widgets/player/layouts/one_art_pages.json"  # player-2 is on the next page

# The middle of the heart, in the default layout: under a title with one line, and with two
HEART = "668,307"
HEART_LOW = "668,350"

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
    "not_liked": LIKE,
    # A two-line title, and the song is in Liked Songs
    "liked": f"{LIKE} --scene liked",
    # The heart is popping in
    "liking": f"{LIKE} --touch {HEART},80,100",
    "no_account": f"{LIKE} --scene no_account",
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
    assert sim.actions(f"{ART} --tap 290,360") == ["spotify.play_pause"]


def test_swipe_the_art_left(sim):
    assert sim.actions(f"{ART} --swipe 400,360,180,360") == ["spotify.next"]


def test_swipe_the_art_right(sim):
    assert sim.actions(f"{ART} --swipe 180,360,400,360") == ["spotify.prev"]


def test_small_wobble_on_the_art_is_a_tap(sim):
    assert sim.actions(f"{ART} --swipe 290,360,319,364") == ["spotify.play_pause"]


def test_short_drag_on_the_art_is_a_skip(sim):
    assert sim.actions(f"{ART} --swipe 290,360,259,364") == ["spotify.next"]


def test_swipe_that_ends_off_the_art(sim):
    assert sim.actions(f"{ART} --swipe 180,360,20,360") == ["spotify.next"]


def test_held_art_moves_away_no_tap_and_no_skip(sim):
    assert sim.actions(f"{ART} --touch 290,360,200,0 {HIGH} --swipe 290,360,80,360") == []


def test_no_controls_on_the_art_by_default(sim):
    assert sim.actions("--tap 290,360 --swipe 400,360,180,360") == []


def test_only_one_of_two_players_with_controls_on_its_art(sim):
    assert sim.actions(f"{ONE_ART} --tap 150,150") == ["spotify.play_pause"]
    assert sim.actions(f"{ONE_ART} --tap 290,500 --swipe 400,500,180,500") == []


def test_without_controls_a_swipe_on_the_art_turns_the_page(sim):
    to_page_2 = f"{ONE_ART_PAGES} --swipe 430,650,130,650 --wait 400"
    assert sim.actions(f"{to_page_2} --tap 150,150") == []
    back = "--swipe 60,150,270,150 --wait 400"
    assert sim.actions(f"{to_page_2} {back} --tap 290,360") == ["spotify.play_pause"]


def test_turning_the_controls_on_the_art_on_and_off(sim):
    # At once, for a player that's there already
    tap = "--wait 100 --tap 290,360"
    assert sim.actions(f"{LIKE} --wait 100 {ART} {tap}") == ["spotify.play_pause"]
    assert sim.actions(f"{ART} --wait 100 {LIKE} {tap}") == []


def test_drag_off_the_art_but_not_sideways(sim):
    assert sim.actions(f"{ART} --swipe 290,360,290,560") == []


def test_tap_on_the_edge_of_the_art_while_the_title_slides_in_over_it(sim):
    assert sim.actions(f"{ART} --tap 656,438 --touch 456,438,80,32 --touch 412,300,16,240") == [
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
    assert sim.actions(f"--scene idle {ART} --tap 290,360") == ["spotify.play_pause"]


def test_nothing_playing_a_second_tap_calls_it_off(sim):
    assert sim.actions("--scene idle --tap 556,438 --tap 556,438 --wait 2000") == [
        "spotify.play_pause",
        "spotify.play_pause",
    ]


def test_nothing_playing_calling_it_off_leaves_the_empty_player(sim):
    sim.assert_same("--scene idle --tap 556,438 --tap 556,438 --wait 2000", "--scene idle")


def test_nothing_playing_no_skipping(sim):
    options = f"--scene idle {ART} --tap 456,438 --tap 656,438 --swipe 400,360,180,360"
    assert sim.actions(options) == []


def test_nothing_playing_skipping_works_once_spotify_plays(sim):
    assert sim.actions("--scene idle --tap 556,438 --wait 1500 --tap 656,438") == [
        "spotify.play_pause",
        "spotify.next",
    ]


def test_no_access_to_spotify_no_controls(sim):
    taps = "--tap 556,438 --tap 290,360 --tap 656,438"
    assert sim.actions(f"--scene no_access {ART} {taps} --swipe 400,360,180,360") == []


# --- Somewhere else, and two of them ------------------------------------------------------------


def test_flipped_buttons(sim):
    assert sim.actions(f"{FLIPPED} --tap 316,368 --tap 416,368 --tap 516,368") == [
        "spotify.prev",
        "spotify.play_pause",
        "spotify.next",
    ]


def test_flipped_tap_and_swipe_on_the_art(sim):
    assert sim.actions(f"{HIGH} --tap 150,290 --swipe 260,290,40,290") == [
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


# --- Liked Songs -------------------------------------------------------------------------------


def around(screenshot, x: int, y: int) -> Image.Image:
    """The heart around (x, y), as big as it gets when it pops."""
    return Image.open(screenshot).convert("RGB").crop((x - 20, y - 20, x + 20, y + 20))


def heart(screenshot, x: int, y: int) -> str:
    """What the heart around (x, y) looks like: "liked", "not liked" or "none"."""
    pixels = list(around(screenshot, x, y).get_flattened_data())
    if any(g - r > 60 for r, g, b in pixels):
        return "liked"
    if any(min(pixel) > 110 for pixel in pixels):
        return "not liked"
    return "none"


@pytest.mark.parametrize(
    "options, shown",
    [
        ("", "none"),  # it's off by default
        (LIKE, "not liked"),
        (f"{LIKE} --scene paused", "not liked"),
        (f"{LIKE} --scene no_account", "none"),
        (f"{LIKE} --scene idle", "none"),
        (f"{LIKE} --scene no_access", "none"),
    ],
)
def test_heart(sim, options, shown):
    assert heart(sim.screenshot(options), 668, 307) == shown


def test_heart_on_the_artist_line_under_two_lines_of_title(sim):
    assert heart(sim.screenshot(f"{LIKE} --scene liked"), 668, 350) == "liked"
    assert heart(sim.screenshot(f"{LIKE} --scene long"), 668, 350) == "not liked"


def test_like_and_unlike(sim):
    assert sim.actions(f"{LIKE} --tap {HEART} --tap {HEART}") == [
        "spotify.like liked=true",
        "spotify.like liked=false",
    ]
    assert sim.actions(f"{LIKE} --scene liked --tap {HEART_LOW}") == ["spotify.like liked=false"]


def test_the_heart_flips_at_once(sim):
    """One frame after the finger lifted"""
    assert heart(sim.screenshot(f"{LIKE} --touch {HEART},80,16"), 668, 307) == "liked"
    liked = f"{LIKE} --scene liked"
    assert heart(sim.screenshot(f"{liked} --touch {HEART_LOW},80,16"), 668, 350) == "not liked"


def test_the_heart_stays_after_the_mac_confirms_it(sim):
    assert heart(sim.screenshot(f"{LIKE} --tap {HEART} --wait 2000"), 668, 307) == "liked"


def heart_size(screenshot, x: int, y: int) -> int:
    """How many pixels the heart around (x, y) covers, filled or not"""
    pixels = around(screenshot, x, y).get_flattened_data()
    return sum(1 for r, g, b in pixels if g - r > 60 or min(r, g, b) > 110)


def test_liking_pops_and_unliking_does_not(sim):
    """The button is still springing back from being held, so a heart that doesn't pop is a little
    bigger than usual"""
    liking = f"{LIKE} --touch {HEART},80"
    assert (
        heart_size(sim.screenshot(f"{liking},40"), 668, 307)
        < heart_size(sim.screenshot(f"{liking},600"), 668, 307) * 0.8
    )
    unliking = f"{LIKE} --scene liked --touch {HEART_LOW},80"
    assert heart_size(sim.screenshot(f"{unliking},40"), 668, 350) >= heart_size(
        sim.screenshot(f"{unliking},600"), 668, 350
    )


def test_drag_off_the_heart_cancels(sim):
    assert sim.actions(f"{LIKE} --swipe 668,307,668,200") == []


@pytest.mark.parametrize("options", ["", f"{LIKE} --scene no_account", f"{LIKE} --scene idle"])
def test_no_heart_no_like(sim, options):
    assert sim.actions(f"{options} --tap {HEART}") == []


def test_heart_somewhere_else(sim):
    assert sim.actions(f"{LOW} --tap 528,447") == ["spotify.like liked=true"]
    assert sim.actions(f"{HIGH} --tap 528,237") == ["spotify.like liked=true"]


def test_two_players_the_hearts_of_both_work(sim):
    assert sim.actions(f"{PLAYERS} --tap 528,97 --tap 668,447") == [
        "spotify.like liked=true",
        'spotify.like liked=false widget="player-2"',
    ]


def test_two_players_both_show_the_like(sim):
    shot = sim.screenshot(f"{PLAYERS} --tap 668,447 --wait 500")
    assert heart(shot, 528, 97) == heart(shot, 668, 447) == "liked"


def test_two_players_only_one_with_a_heart(sim):
    """Each gets its own spotify.liked"""
    shot = sim.screenshot(f"{ONE_HEART} --tap 528,97 --wait 500")
    assert heart(shot, 528, 97) == "liked"
    assert heart(shot, 668, 447) == "none"
    assert sim.actions(f"{ONE_HEART} --tap 668,447") == []


def test_turning_the_heart_on_and_off(sim):
    """The Mac sends spotify.liked again when the settings change"""
    default = "--layout host/sidebox_host/default_layout.json"
    assert heart(sim.screenshot(f"{default} --wait 300 {LIKE} --wait 100"), 668, 307) == "not liked"
    assert heart(sim.screenshot(f"{LIKE} --wait 300 {default} --wait 100"), 668, 307) == "none"
