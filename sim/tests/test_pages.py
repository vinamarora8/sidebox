"""Several pages of widgets: swiping between them, and what happens to the widgets meanwhile."""

import itertools
import json

import pytest
from PIL import Image, ImageChops
from simulator import DEFAULT, REPO

THREE = "--layout sim/layouts/pages.json"  # the default layout, a mixed page, and two widgets
LANDED = "--wait 400"  # after a swipe

# From empty places on each page, so that they are about nothing else
TO_NEXT = f"--swipe 430,570,130,570 {LANDED}"
TO_PREVIOUS = f"--swipe 290,570,590,570 {LANDED}"

# A tap that tells the pages apart, and the actions that it sends there
FIRST = ("--tap 556,438", ["spotify.play_pause"])
SECOND = ("--tap 360,290", ['macro.run id="lock"'])
THIRD = ("--tap 486,228", ['spotify.play_pause widget="player-2"'])

SCENES = {
    "pages": THREE,
    "page_2": f"{THREE} {TO_NEXT}",
    "swiping": f"{THREE} --drag 430,570,130,570,200,0,0",
    "swiping_past_the_end": f"{THREE} --drag 130,570,580,570,200,0,0",
}


@pytest.fixture
def layout_file(tmp_path):
    """A file with some of the widgets of THREE."""
    widgets = json.loads((REPO / "sim/layouts/pages.json").read_text())["widgets"]

    def write(name: str, keep) -> str:
        file = tmp_path / f"{name}.json"
        file.write_text(json.dumps({"widgets": [w for w in widgets if keep(w)]}))
        return f"--layout {file}"

    return write


@pytest.mark.parametrize("name", SCENES)
def test_scene(sim, name):
    sim.save_scene(name, SCENES[name])


def assert_on(sim, page: tuple[str, list[str]], swipes: str) -> None:
    """A swipe itself sends nothing, and the widgets of that page are on the screen after it."""
    __tracebackhide__ = True
    tap, actions = page
    assert sim.actions(f"{THREE} {swipes} {tap}") == actions


# --- From page to page --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("swipes", "page"),
    [
        ("", FIRST),
        (TO_NEXT, SECOND),
        (f"{TO_NEXT} {TO_NEXT}", THIRD),
        (f"{TO_NEXT} {TO_NEXT} {TO_PREVIOUS}", SECOND),
        (f"{TO_NEXT} {TO_PREVIOUS}", FIRST),
        (TO_PREVIOUS, FIRST),  # there's nothing before it
        (f"{TO_NEXT} {TO_NEXT} {TO_NEXT}", THIRD),  # nor after it
    ],
)
def test_swipe(sim, swipes, page):
    assert_on(sim, page, swipes)


def test_there_and_back_leaves_nothing_behind(sim):
    sim.assert_same(f"{THREE} {TO_NEXT} {TO_PREVIOUS}", f"{THREE} --wait 1680")


def test_short_drag_goes_back(sim):
    assert_on(sim, FIRST, f"--drag 430,570,260,570,300,100 {LANDED}")


def test_long_drag_goes_on_even_if_it_ends_slowly(sim):
    assert_on(sim, SECOND, f"--drag 430,570,200,570,300,200 {LANDED}")


def test_quick_flick_goes_on_even_if_it_is_short(sim):
    assert_on(sim, SECOND, f"--drag 430,570,330,570,80 {LANDED}")


def test_drag_and_quick_flick_back_stays(sim):
    drag = "--drag 500,570,150,570,300,0,0 --drag 150,570,300,570,80"
    assert_on(sim, FIRST, f"{drag} {LANDED}")


@pytest.mark.parametrize(("ms", "page"), [(430, SECOND), (700, FIRST)], ids=["quick", "slow"])
def test_how_quick_a_flick_is(sim, ms, page):
    """About 280 and 170 px per second"""
    assert_on(sim, page, f"--drag 430,570,310,570,{ms} {LANDED}")


def moved_right(sim, swipes: str) -> int:
    """How far the first page is to the right. What's left of it is plain."""
    screen = Image.open(sim.screenshot(f"{THREE} {swipes}")).convert("RGB")
    row = [screen.getpixel((x, 650)) for x in range(720)]
    return next(x for x in range(720) if row[x] != row[0])


@pytest.mark.parametrize("ms", [300, 5000])
def test_past_the_end_it_moves_a_third(sim, ms):
    """However slow the finger is. A bit less: the first few px only show that it's a swipe."""
    assert 85 < moved_right(sim, f"--drag 200,570,500,570,{ms},0,0") < 100


def test_catch_a_page_that_springs_back(sim):
    """It stays under the finger."""
    pull = "--drag 200,570,680,570,300,0,32"
    let_go = moved_right(sim, f"{pull} --wait 32")
    assert moved_right(sim, f"{pull} --drag 400,570,460,570,32,0,0") > let_go


def test_never_more_than_one_page_at_a_time(sim):
    assert_on(sim, SECOND, f"--swipe 715,570,5,570 {LANDED}")


def test_next_swipe_while_the_last_one_is_landing(sim):
    flick = "--drag 430,570,230,570,80,0,60"
    assert_on(sim, THIRD, f"{flick} {flick} {LANDED}")


def test_up_and_down_is_no_swipe(sim):
    assert_on(sim, FIRST, f"--swipe 430,575,400,200 {LANDED}")
    # Also if it goes sideways after that
    assert_on(sim, FIRST, f"--drag 430,575,430,530,100,0,0 --drag 430,530,130,530,100 {LANDED}")


def test_one_page_does_not_move(sim):
    """And has no dots."""
    sim.assert_same(f"{DEFAULT} {TO_NEXT}", f"{DEFAULT} --wait 840")
    sim.assert_same(f"{DEFAULT} --drag 430,570,130,570,200,0,0", f"{DEFAULT} --wait 200")


# --- What's on the screen meanwhile --------------------------------------------------------------

STILL = f"--scene paused {THREE}"  # nothing on the first two pages moves by itself


def side_by_side(sim) -> Image.Image:
    """The first two pages."""
    both = Image.new("RGB", (1440, 720))
    both.paste(Image.open(sim.screenshot(f"{STILL} --wait 1000")), (0, 0))
    both.paste(Image.open(sim.screenshot(f"{STILL} --wait 1000 {TO_NEXT}")), (720, 0))
    return both


def swiping(sim, touches: str) -> Image.Image:
    return Image.open(sim.screenshot(f"{STILL} --wait 1000 {touches}")).convert("RGB")


def find(screen: Image.Image, pages: Image.Image) -> int:
    """Where in `pages` this is, in px from the left. By one row, which goes through the widgets."""
    row = screen.crop((0, 60, 720, 61)).tobytes()
    where = range(pages.width - 719)
    return next(x for x in where if pages.crop((x, 60, x + 720, 61)).tobytes() == row)


def looks_like(screen: Image.Image, pages: Image.Image, x: int) -> bool:
    """Apart from the dots. LVGL leaves out the last faint column of a letter if a page is drawn in
    two parts right there, so that doesn't count."""
    difference = ImageChops.difference(screen, pages.crop((x, 0, x + 720, 720)))
    difference.paste(0, (0, 704, 720, 712))
    return difference.point(lambda level: level if level > 40 else 0).getbbox() is None


def lit_dot(screen: Image.Image) -> int:
    dots = [screen.getpixel((x, 708)) for x in (340, 360, 380)]
    return dots.index(max(dots))


FAR = "--drag 700,570,30,570,200,60,0"
SWIPES = {
    "a_bit": "--drag 430,570,400,570,200,60,0",
    "half": "--drag 430,570,130,570,200,60,0",
    "far": FAR,
    "back": f"{TO_NEXT} --drag 290,570,590,570,200,60,0",
    # Of the pages on the screen, one is always another one
    "back_and_forth": f"{TO_NEXT} --drag 400,570,100,570,200,0,0 --drag 100,570,700,570,300,60,0",
}


@pytest.mark.parametrize("touches", SWIPES.values(), ids=SWIPES)
def test_pages_move_side_by_side(sim, touches):
    """They look the same as when they're still. The dots stay where they are."""
    pages = side_by_side(sim)
    screen = swiping(sim, touches)
    x = find(screen, pages)
    assert 0 < x < 720
    assert looks_like(screen, pages, x)
    assert lit_dot(screen) == (1 if x > 360 else 0)


def test_pages_catch_up_with_a_quick_finger(sim):
    """The board can't draw a whole page at once, so they're a bit behind, but not for long."""
    pages = side_by_side(sim)
    flick = "--drag 700,570,100,570,64"
    where = [find(swiping(sim, f"{flick},{ms},0"), pages) for ms in (0, 16, 32, 200)]
    assert where == sorted(where)
    assert where[1] - where[0] == where[2] - where[1] == 96
    assert where[-1] > 400


def test_quick_flicks_in_a_row_never_jump(sim, tmp_path):
    """Each one goes on to the next page, long before the pages have caught up."""
    file = tmp_path / "six.json"
    macro = {"type": "macro", "id": "lock", "x": 304, "y": 24, "w": 112, "h": 112, "page": 5}
    file.write_text(json.dumps({"widgets": [macro]}))
    flicks = " ".join(["--drag 640,570,340,570,48,0,16"] * 5)

    def left_edge(ms: int) -> int:
        """Of the only widget, on the last page."""
        shot = sim.screenshot(f"--layout {file} --wait 300 {flicks} --wait {ms}")
        row = Image.open(shot).convert("RGB").crop((0, 80, 720, 81))
        return next((x for x in range(720) if row.getpixel((x, 0)) != row.getpixel((0, 0))), 720)

    where = [left_edge(ms) for ms in range(0, 800, 16)]
    assert where[0] == 720 and where[-1] == 304
    assert all(0 <= before - after <= 96 for before, after in itertools.pairwise(where))


# --- A swipe that starts on a widget ------------------------------------------------------------


@pytest.mark.parametrize("start", ["556,438", "640,640", "290,120"], ids=["play", "github", "tile"])
def test_swipe_from_a_widget_turns_the_page_and_nothing_else(sim, start):
    x, y = start.split(",")
    assert_on(sim, SECOND, f"--swipe {start},{int(x) - 280},{y} {LANDED}")


def test_button_that_a_swipe_started_on_springs_back(sim):
    hold_and_swipe = "--drag 500,640,500,640,300,0,0 --drag 500,640,200,640,200"
    assert_on(sim, SECOND, f"{hold_and_swipe} {LANDED}")
    sim.assert_same(
        f"{THREE} {hold_and_swipe} {LANDED} {TO_PREVIOUS}",
        f"{THREE} {hold_and_swipe.replace('640', '570')} {LANDED} {TO_PREVIOUS}",
    )


@pytest.mark.parametrize(
    ("scene", "start"),
    [("no_mic", "300,640"), ("no_access", "556,438"), ("no_access", "400,360"),
     ("idle", "600,521"), ("no_volume", "120,400")],
    ids=["button", "play", "art", "seek", "rail"],
)  # fmt: skip
def test_swipe_from_something_disabled(sim, scene, start):
    """Also if it would have drags of its own."""
    x, y = start.split(",")
    # The lock button on the second page is always there
    assert_on(sim, SECOND, f"--scene {scene} --swipe {start},{int(x) - 110},{y} {LANDED}")


def test_drag_off_a_button_after_swiping_back_does_not_press_it(sim):
    there = "--drag 640,640,440,640,150,0,0"
    assert sim.actions(f"{THREE} {there} --drag 440,640,640,640,150") == []


def test_art_still_skips(sim):
    assert sim.actions(f"{THREE} --swipe 400,360,180,360 {LANDED} {FIRST[0]}") == [
        "spotify.next",
        *FIRST[1],
    ]


def test_seek_bar_still_seeks(sim):
    actions = sim.actions(f"{THREE} --drag 366,521,509,521,240 {LANDED} {FIRST[0]}")
    assert [action.split()[0] for action in actions] == ["spotify.seek", "spotify.play_pause"]


def test_rail_keeps_a_drag_that_goes_sideways(sim):
    actions = sim.actions(f"{THREE} --drag 80,400,300,267,200 {LANDED} {FIRST[0]}")
    assert actions[-1] == FIRST[1][0]
    assert all(action.startswith("volume.set") for action in actions[:-1])


def test_own_drags_on_another_page(sim):
    rail = sim.actions(f"{THREE} {TO_NEXT} --drag 640,400,420,267,200 {LANDED} {SECOND[0]}")
    assert rail[0].startswith("volume.set")
    assert rail[-1] == SECOND[1][0]


# --- What the Mac sends -------------------------------------------------------------------------


def test_widgets_on_other_pages_are_up_to_date(sim):
    """A pause on the first page shows on the player of the third one, which was never touched."""
    turn = f"{TO_NEXT} {TO_NEXT}"
    playing = f"{THREE} --wait 1000 {turn}"
    paused = f"{THREE} --tap 556,438 --wait 680 {turn}"
    sim.assert_different(playing, paused)
    sim.assert_same(paused, f"{paused} --wait 160")  # nothing on it moves anymore


def test_waiting_screen_covers_every_page(sim):
    sim.assert_same(f"--scene waiting {THREE} {TO_NEXT} --wait 6000", "--scene waiting")


def test_mac_goes_away_during_a_swipe(sim):
    """There's no message for 5s. Then the Mac is back, with the finger still down."""
    held = f"--scene waiting {THREE} --wait 3000 --drag 430,570,130,570,200,3000,0"
    sim.assert_same(held, "--scene waiting")
    sim.assert_same(f"{held} {THREE} --touch 130,570,800,0", f"--scene waiting {THREE} --wait 800")


def test_page_on_the_screen_stays_when_others_change(sim, layout_file):
    without_last = layout_file("two", lambda w: w.get("page", 0) < 2)
    assert_on(sim, SECOND, f"{TO_NEXT} {without_last} --wait 100")


def test_page_on_the_screen_goes_away(sim, layout_file):
    without_last = layout_file("two", lambda w: w.get("page", 0) < 2)
    assert_on(sim, SECOND, f"{TO_NEXT} {TO_NEXT} {without_last} --wait 100")
    assert_on(sim, FIRST, f"{TO_NEXT} {TO_NEXT} {DEFAULT} --wait 100")


def test_new_layout_while_a_page_lands(sim):
    flick = "--drag 430,570,230,570,80,0,60"
    assert_on(sim, SECOND, f"{flick} {DEFAULT} {THREE} --wait 100 {TO_NEXT}")
    assert sim.actions(f"{THREE} {flick} {DEFAULT} {FIRST[0]}") == FIRST[1]


def test_new_layout_ends_a_swipe(sim):
    """With the finger still down, which then does nothing until it lifts."""
    half = "--drag 430,570,130,570,200,0,0"
    sim.assert_same(f"{THREE} {half} {DEFAULT} --touch 130,570,400,0", f"{DEFAULT} --wait 600")
    assert sim.actions(f"{THREE} {half} {DEFAULT} --drag 130,570,400,360,200") == []
