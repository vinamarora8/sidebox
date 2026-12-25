"""Several pages of widgets: the row of small pages below the screen, and moving widgets around."""

import itertools
import json
import re

import pytest
from editor import CLAUDE_NAME, GITHUB_NAME, LOCK_NAME, SMALLEST, Editor
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect

CLOCK = {"type": "clock", "x": 24, "y": 24, "w": 252, "h": 182}
GITHUB = {"type": "github", "x": 584, "y": 584, "w": 112, "h": 112}
LOCK = {"type": "macro", "id": "lock", "x": 24, "y": 24, "w": 112, "h": 112}
CLAUDE = {"type": "claude", "x": 24, "y": 234, "w": 252, "h": 182}
# On the first page, on the second, and on the third
THREE = {"widgets": [CLOCK, GITHUB, LOCK | {"page": 1}, CLAUDE | {"page": 2}]}
# The first page has no room for anything else
FULL = {"widgets": [*DEFAULT_LAYOUT["widgets"], LOCK | {"page": 1}]}

TEN = {"widgets": [CLOCK | {"page": page, "name": f"clock-{page}"} for page in range(10)]}

OPENS_MS = 900  # more than a widget has to be held over a small page


class Pages:
    def __init__(self, editor: Editor) -> None:
        self.editor = editor
        self.mouse = editor.page.mouse
        self.all = editor.page.locator(".page:not(.add)")
        self.add = editor.page.get_by_role("button", name="New page")

    def tab(self, number: int):
        """One of the small pages, counted from 1 like on the page."""
        return self.editor.page.get_by_role("button", name=f"Page {number} of")

    def expect(self, number: int, count: int) -> None:
        """Which one is on the screen, and how many there are."""
        expect(self.all).to_have_count(count)
        expect(self.tab(number)).to_have_attribute("aria-current", "page")
        dots = self.editor.page.locator("#dots i")
        expect(dots).to_have_count(count if count > 1 else 0)
        if count > 1:
            expect(dots.nth(number - 1)).to_have_class("on")

    def move_to(self, target) -> None:
        box = target.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        self.mouse.move(x, y - 60, steps=3)
        self.mouse.move(x, y, steps=3)

    def hold_over(self, name: str, target) -> None:
        """Drag a widget from the screen onto a small page."""
        self.editor.press(name)
        self.move_to(target)

    def drop_on(self, name: str, target) -> None:
        self.hold_over(name, target)
        self.mouse.up()

    def cross(self, number: int):
        return self.editor.page.get_by_role("button", name=f"Remove page {number}", exact=True)

    def remove(self, number: int) -> None:
        self.tab(number).hover()
        self.cross(number).click()

    @property
    def file(self) -> dict[str, int]:
        """The page of each widget in the file, counted from 0 like there."""
        widgets = self.editor.file["widgets"]
        return {widget.get("name") or widget["type"]: widget.get("page", 0) for widget in widgets}


@pytest.fixture
def open_pages(open_editor):
    return lambda layout=THREE, **state: Pages(open_editor(layout, **state))


# --- From page to page --------------------------------------------------------------------------


def test_one_page(open_pages):
    """Everything is like without pages, apart from the row."""
    pages = open_pages(DEFAULT_LAYOUT)
    pages.expect(1, 1)
    expect(pages.cross(1)).to_have_count(0)
    expect(pages.editor.row("Clock").locator(".note")).to_have_text("On the screen")


def test_click_shows_a_page(open_pages):
    pages = open_pages()
    pages.expect(1, 3)
    assert set(pages.editor.shown()) == {"Clock", GITHUB_NAME}
    pages.tab(2).click()
    pages.expect(2, 3)
    assert set(pages.editor.shown()) == {LOCK_NAME}
    pages.tab(3).focus()
    pages.editor.page.keyboard.press("Enter")
    pages.expect(3, 3)
    assert set(pages.editor.shown()) == {CLAUDE_NAME}
    assert pages.editor.saves == []


def test_library_says_which_page(open_pages):
    """Also of the ones that aren't on the screen right now, and to a screen reader."""
    pages = open_pages({"widgets": [*THREE["widgets"], CLOCK | {"name": "clock-2", "page": 2}]})
    notes = {name: pages.editor.row(name).locator(".note") for name in (LOCK_NAME, "Clock", "Mute")}
    expect(notes[LOCK_NAME]).to_have_text("On page 2")
    expect(notes["Clock"]).to_have_text("On pages 1, 3")
    expect(notes["Mute"]).to_have_text("Turns the sound off")
    expect(pages.editor.row(LOCK_NAME)).to_have_accessible_name(
        "Lock: on page 2. Enter adds another one."
    )
    pages.tab(2).click()
    expect(pages.editor.row(LOCK_NAME)).to_have_accessible_name(
        "Lock: on page 2. Enter adds another one, Delete takes it off the screen."
    )


def test_library_counts_several_on_a_page(open_pages):
    lower = {"y": 234, "page": 1}
    copies = [LOCK, LOCK | {"name": "b", "page": 1}, LOCK | {"name": "c"} | lower]
    pages = open_pages({"widgets": copies})
    note = pages.editor.row(LOCK_NAME).locator(".note")
    expect(note).to_have_text("3 on pages 1, 2")
    pages.editor.mac(f"mac.state.layout = {json.dumps({'widgets': copies[1:]})}")
    expect(note).to_have_text("2 on page 2")


def test_settings_close_with_their_page(open_pages):
    pages = open_pages()
    pages.editor.click(GITHUB_NAME)
    title = pages.editor.settings.locator("h2")
    expect(title).to_have_text(GITHUB_NAME)
    pages.tab(1).click()
    expect(title).to_have_text("Page 1")
    pages.editor.click(GITHUB_NAME)
    pages.tab(2).click()
    expect(title).to_have_text("Page 2")


def test_settings_close_when_their_widget_goes_to_another_page(open_pages):
    """In the file, and with an undo."""
    pages = open_pages()
    title = pages.editor.settings.locator("h2")
    pages.editor.click(GITHUB_NAME)
    elsewhere = [CLOCK, GITHUB | {"page": 1, "x": 304}, *THREE["widgets"][2:]]
    pages.editor.mac(f"mac.state.layout = {json.dumps({'widgets': elsewhere})}")
    expect(title).to_have_text("Page 1")
    pages.editor.page.keyboard.press("Escape")  # there's nothing to go back to
    pages.drop_on("Clock", pages.tab(2))
    pages.editor.click("Clock")
    pages.editor.run("undo")
    expect(title).to_have_text(re.compile("^Page"))


@pytest.mark.parametrize("width", [SMALLEST["width"], 1258])
def test_small_window(open_pages, width):
    """All pages can be reached, and the message stays next to them."""
    pages = open_pages(TEN)
    pages.editor.page.set_viewport_size(SMALLEST | {"width": width})
    screen = pages.editor.page.locator("#device").bounding_box()
    last, message = pages.add.bounding_box(), pages.editor.message.bounding_box()
    assert last["x"] + last["width"] <= screen["x"] + screen["width"] + 1
    assert pages.tab(1).bounding_box()["x"] >= screen["x"]
    assert last["width"] >= 22
    assert last["width"] == pytest.approx(last["height"], abs=0.5)
    pages.tab(5).hover()
    cross = pages.cross(5).bounding_box()
    assert cross["width"] == 16
    assert message["y"] + message["height"] <= cross["y"]
    pages.tab(10).click()
    pages.expect(10, 10)


def test_the_file_changes(open_pages):
    """The page on the screen stays, unless it's gone."""
    pages = open_pages()
    pages.tab(3).click()
    pages.editor.mac(f"mac.state.layout = {json.dumps({'widgets': THREE['widgets'][1:]})}")
    pages.expect(3, 3)
    pages.editor.mac(f"mac.state.layout = {json.dumps({'widgets': THREE['widgets'][:3]})}")
    pages.expect(2, 2)


def test_widgets_are_in_their_places_when_a_page_opens(open_pages):
    """They don't move there, and the digits of the clock don't roll in."""
    pages = open_pages({"widgets": [LOCK, CLOCK | {"page": 1}]})
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    pages.tab(2).click()
    assert running_animations(pages, "Clock") == []


@pytest.mark.parametrize("source, target, way", [(1, 2, 1), (1, 3, 1), (3, 1, -1)])
def test_click_slides_to_a_page(open_pages, source, target, way):
    """Like a swipe, and as far as one: the pages in between don't come by."""
    pages = open_pages()
    pages.tab(source).click()
    names = {1: "Clock", 2: LOCK_NAME, 3: CLAUDE_NAME}
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    pages.tab(target).click()
    # All at once, since they're moving
    x = pages.editor.page.evaluate("""() => Object.fromEntries(
      [...document.querySelectorAll('.place')].map((place) => {
        return [place.ariaLabel.split(':')[0], place.getBoundingClientRect().x];
      }))""")
    width = pages.editor.page.locator("#board").bounding_box()["width"]
    assert x[names[target]] - x[names[source]] == pytest.approx(way * width, abs=1)
    if target != 2 and source != 2:
        assert names[2] not in x
    pages.editor.page.wait_for_timeout(SWIPE_OVER_MS)
    assert names[source] not in pages.editor.shown()
    pages.expect(target, 3)


def test_clicks_right_after_each_other(open_pages):
    """The second slide starts from where the first one was going. The screen is never empty."""
    pages = open_pages(TEN)
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    pages.tab(10).click()
    pages.editor.page.wait_for_timeout(80)
    pages.tab(1).click()
    on_screen = pages.editor.page.evaluate("""() => {
      const screen = board.getBoundingClientRect();
      return [...document.querySelectorAll('.place')].filter((place) => {
        const { left, right } = place.getBoundingClientRect();
        return right > screen.left && left < screen.right;
      }).length;
    }""")
    assert on_screen > 0
    pages.expect(1, 10)


def test_remove_a_page_while_it_slides_in(open_pages):
    """The page after it is there at once, and nothing of the others."""
    pages = open_pages()
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    pages.tab(2).click()
    pages.editor.page.keyboard.press("Delete")
    assert set(pages.editor.shown()) == {CLAUDE_NAME}
    pages.expect(2, 2)


def test_drag_a_widget_while_its_page_slides_in(open_pages):
    """It's held where it was pressed."""
    pages = open_pages({"widgets": [LOCK, CLAUDE | {"page": 1}]})
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    pages.tab(2).click()
    claude = pages.editor.page.locator(".place:has(.claude)")
    pages.editor.page.wait_for_timeout(80)  # most of the way
    box = claude.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    pages.mouse.move(x, y)
    pages.mouse.down()
    pages.mouse.move(x + 10, y)
    pages.mouse.move(x + 20, y)
    expect(claude).to_contain_class("held")
    box = claude.bounding_box()
    assert box["x"] <= x + 20 <= box["x"] + box["width"]
    pages.mouse.up()


def test_empty_page_says_what_to_do(open_pages):
    pages = open_pages()
    expect(pages.editor.message).to_contain_text("onto another page")
    pages.add.click()
    expect(pages.editor.message).to_have_text(
        "Drag a widget onto this page to show it on the sidebox."
    )
    expect(pages.editor.settings).to_contain_text("This page is empty.")
    pages.editor.row("Mute").focus()
    pages.editor.page.keyboard.press("Enter")
    expect(pages.editor.settings).to_contain_text("Click a widget to see its settings.")


# --- With the keyboard --------------------------------------------------------------------------


@pytest.mark.parametrize("way", ["swipe", "reorder", "cross", "undo", "reset", "new page"])
def test_focus_goes_along_with_the_page_on_the_screen(open_pages, way):
    """Delete is never for a page that only has the number of the one with the focus."""
    pages = open_pages()
    pages.tab(3).click()
    if way == "swipe":
        swipe(pages, back(FLICK))
        number = 2
    elif way == "reorder":
        drag_page(pages, pages.tab(3), pages.tab(1))
        pages.mouse.up()
        number = 1
    elif way == "cross":
        pages.remove(1)
        number = 2
    elif way == "undo":
        pages.editor.page.keyboard.press("Delete")
        pages.editor.run("undo")
        number = 3
    elif way == "reset":
        pages.editor.run("reset")
        number = 1
    else:
        pages.add.click()
        number = 4
    expect(pages.tab(number)).to_have_attribute("aria-current", "page")
    expect(pages.tab(number)).to_be_focused()


@pytest.mark.parametrize("way", ["reorder", "a bit", "cancel", "cross"])
def test_delete_is_still_for_the_widget(open_pages, way):
    """It's selected, and using the mouse on the pages doesn't change that."""
    pages = open_pages()
    pages.editor.click(GITHUB_NAME)
    if way == "cross":
        pages.remove(2)
    else:
        drag_page(pages, pages.tab(3), pages.tab(3 if way == "a bit" else 1))
        if way == "a bit":
            expect(pages.editor.page.locator(".page-item.moving")).to_have_count(1)
        if way == "cancel":
            pages.editor.page.keyboard.press("Escape")
        pages.mouse.up()
    expect(pages.editor.settings.locator("h2")).to_have_text(GITHUB_NAME)
    pages.editor.page.keyboard.press("Delete")
    left = {"clock", "claude"} if way == "cross" else {"clock", "macro", "claude"}
    assert set(pages.file) == left


def test_keyboard_focus_on_a_page(open_pages):
    """The message is about what Delete does then, and only that page is blue."""
    pages = open_pages()
    pages.editor.click(GITHUB_NAME)
    pages.tab(2).focus()
    pages.editor.page.keyboard.press("Tab")
    expect(pages.tab(3)).to_be_focused()
    expect(pages.editor.message).to_have_text(
        "Press Enter to show this page, or Delete to remove it."
    )
    blue = pages.editor.style(".page:focus-visible", "outlineColor")
    assert pages.editor.style(".page.on", "outlineColor") != blue
    pages.editor.place(GITHUB_NAME).focus()
    expect(pages.editor.message).to_contain_text("Press Delete or drag it")


def test_delete_after_a_click_on_a_page(open_pages):
    """It has the focus, but doesn't look like with the keyboard."""
    pages = open_pages()
    pages.editor.click(GITHUB_NAME)
    pages.tab(2).click()
    expect(pages.tab(2)).to_be_focused()
    expect(pages.editor.page.locator(".page:focus-visible")).to_have_count(0)
    expect(pages.editor.message).to_contain_text("Drag widgets to rearrange them")
    pages.editor.page.keyboard.press("Delete")
    pages.expect(2, 2)
    assert pages.file == {"clock": 0, "github": 0, "claude": 1}


def test_holding_delete_removes_one_page(open_pages):
    pages = open_pages()
    pages.tab(3).focus()
    pages.editor.page.keyboard.down("Delete")
    for _ in range(3):
        pages.editor.page.keyboard.down("Delete")  # repeats, since it's still down
    pages.expect(1, 2)


# --- Swiping with two fingers -------------------------------------------------------------------

SWIPE_OVER_MS = 600  # the wheel has stopped, and the page has landed
FLICK = [4, 20, 50, 40]


def scroll(pages: Pages, deltas: list[int], dy: int = 0, phase: str = "move") -> None:
    """Over the middle of the screen, with a delta every 16 ms. Like the Mac app says it."""
    pages.editor.page.evaluate(
        """async ([deltas, dy, phase]) => {
          const { x, y, width, height } = board.getBoundingClientRect();
          const point = { x: x + width / 2, y: y + height / 2 };
          for (const dx of deltas) {
            sidebox.onscroll({ phase, ...point, dx, dy, time: performance.now() });
            await new Promise((done) => setTimeout(done, 16));
          }
        }""",
        [deltas, dy, phase],
    )


def touch(pages: Pages) -> None:
    scroll(pages, [0], phase="start")


def lift(pages: Pages) -> None:
    scroll(pages, [0], phase="end")


def swipe(pages: Pages, deltas: list[int], dy: int = 0) -> None:
    touch(pages)
    scroll(pages, deltas, dy)
    lift(pages)
    pages.editor.page.wait_for_timeout(SWIPE_OVER_MS)


def strip_x(pages: Pages) -> float:
    """Where the pages are right now, in board pixels."""
    return pages.editor.page.evaluate("new DOMMatrix(getComputedStyle(strip).transform).e")


def back(deltas: list[int]) -> list[int]:
    return [-delta for delta in deltas]


def test_swipe_to_another_page(open_pages):
    """The settings are about that page then."""
    pages = open_pages()
    pages.editor.click(GITHUB_NAME)
    swipe(pages, FLICK)
    pages.expect(2, 3)
    assert set(pages.editor.shown()) == {LOCK_NAME}
    expect(pages.editor.settings.locator("h2")).to_have_text("Page 2")
    swipe(pages, back(FLICK))
    pages.expect(1, 3)
    assert set(pages.editor.shown()) == {"Clock", GITHUB_NAME}
    assert pages.editor.saves == []


def test_mouse_wheel(open_pages):
    """There are no fingers to lift, so it's let go once it stops. One page, however far."""
    pages = open_pages()
    scroll(pages, [80] * 12, phase="wheel")
    pages.expect(1, 3)
    pages.editor.page.wait_for_timeout(SWIPE_OVER_MS)
    pages.expect(2, 3)
    pages.editor.drop(LOCK_NAME, 24, 234)
    assert LOCK | {"page": 1, "y": 234} in pages.editor.file["widgets"]


def test_trackpad_right_after_the_wheel(open_pages):
    """What stopped is the wheel, not the fingers."""
    pages = open_pages()
    scroll(pages, [80], phase="wheel")
    touch(pages)
    scroll(pages, [40] * 8)
    pages.editor.page.wait_for_timeout(SWIPE_OVER_MS)
    pages.expect(1, 3)
    lift(pages)
    pages.expect(2, 3)


def test_click_right_after_a_swipe(open_pages):
    """What's on it can be clicked while it lands. The page next to it can't get the focus."""
    pages = open_pages()
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    touch(pages)
    scroll(pages, [80] * 4)
    lift(pages)
    expect(pages.editor.place("Clock")).to_have_js_property("inert", True)
    pages.editor.page.wait_for_timeout(100)  # nearly there
    pages.editor.click(LOCK_NAME)
    expect(pages.editor.settings.locator("h2")).to_have_text(LOCK_NAME)
    expect(pages.editor.place("Clock")).to_have_count(0)


def test_quick_swipes(open_pages):
    """What's in view doesn't go away or jump when the next page opens."""
    pages = open_pages(TEN)
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    # All at once, so that hardly anything has landed in between
    steps = pages.editor.page.evaluate("""() => {
      const { x: left, y: top, width } = board.getBoundingClientRect();
      const scroll = (phase, dx) => sidebox.onscroll(
        { phase, dx, dy: 0, x: left + 100, y: top + 100, time: performance.now() });
      const inView = () => new Map([...document.querySelectorAll('.place')]
        .map((place) => [place, place.getBoundingClientRect()])
        .filter(([, { left: from, right: to }]) => to > left && from < left + width)
        .map(([place, { x }]) => [place, x]));
      const steps = [];
      const note = (action) => {
        const before = inView();
        action();
        const after = inView();
        const moves = [...before].map(([place, x]) => {
          return after.has(place) ? Math.abs(after.get(place) - x) : null;
        });
        steps.push({ count: before.size, moves });
      };
      for (const dx of [60, 60, 60, 600]) {
        note(() => scroll('start', 20));
        scroll('move', dx);
        note(() => scroll('end', 0));
      }
      return steps;
    }""")
    for step in steps:
        assert step["count"] > 0
        assert all(move is not None and move < 25 for move in step["moves"]), steps
    pages.expect(5, 10)


def test_pages_stay_with_the_fingers(open_pages):
    """However far they go: nothing turns before they're lifted, and they can change their mind."""
    pages = open_pages()
    start = strip_x(pages)
    touch(pages)
    scroll(pages, [40] * 8)
    far = strip_x(pages)
    assert far < start - 250
    pages.editor.page.wait_for_timeout(SWIPE_OVER_MS)  # held still
    assert strip_x(pages) == far
    pages.expect(1, 3)
    scroll(pages, [-40] * 7)
    assert strip_x(pages) > start - 100
    lift(pages)
    pages.expect(1, 3)
    swipe(pages, [40] * 40)
    pages.expect(2, 3)  # one page per swipe


def test_there_and_back_again(open_pages):
    """Also if the fingers went much further than the pages can. That's quick in a small window."""
    pages = open_pages()
    pages.editor.page.set_viewport_size({"width": 860, "height": 466})
    pages.tab(2).click()
    start = strip_x(pages)
    touch(pages)
    scroll(pages, [100] * 5)
    assert strip_x(pages) == start - 720
    scroll(pages, [-100] * 5)
    assert strip_x(pages) == start
    lift(pages)
    pages.expect(2, 3)
    touch(pages)
    scroll(pages, [100, 100, 100, -100, -100, -95])  # not all the way, but still fast
    lift(pages)
    pages.expect(2, 3)


@pytest.mark.parametrize("way", ["cancel", "never lifted"])
def test_interrupted_swipe(open_pages, way):
    """It goes back, also if the Mac never said how it ended. The next one has nothing of it."""
    pages = open_pages()
    touch(pages)
    scroll(pages, [40] * 8)
    if way == "cancel":
        scroll(pages, [0], phase="cancel")
    else:
        swipe(pages, [1])
    pages.editor.page.wait_for_timeout(SWIPE_OVER_MS)
    assert strip_x(pages) == 0
    pages.expect(1, 3)
    scroll(pages, [40] * 8)  # the rest of one that started before the page was loaded again
    assert strip_x(pages) == 0


def test_swipe_that_starts_next_to_the_screen(open_pages):
    pages = open_pages()
    pages.editor.mac("sidebox.onscroll({ phase: 'start', x: 100, y: 300, dx: 0, dy: 0, time: 0 })")
    scroll(pages, [40] * 8)
    assert strip_x(pages) == 0


def test_swipe_back_during_a_slide_from_far_away(open_pages):
    """The page that was left stays in view, and swiping back goes there. That's what you see."""
    pages = open_pages()
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    pages.tab(3).click()
    # All at once, since it's moving
    before, after = pages.editor.page.evaluate("""() => {
      const seen = () => [...document.querySelectorAll('.place')]
        .find((place) => place.ariaLabel.startsWith('Clock'))?.getBoundingClientRect().x;
      const { x: left, y: top } = board.getBoundingClientRect();
      const event = { x: left + 100, y: top + 100, dy: 0, time: performance.now() };
      const before = seen();
      sidebox.onscroll({ ...event, phase: 'start', dx: -CLAIM_PX - 1 });
      return [before, seen()];
    }""")
    assert after == pytest.approx(before, abs=15)
    scroll(pages, [-40] * 8)
    lift(pages)
    pages.expect(1, 3)
    pages.editor.page.wait_for_timeout(SWIPE_OVER_MS)
    assert set(pages.editor.shown()) == {"Clock", GITHUB_NAME}
    assert strip_x(pages) == 0


def test_short_swipe(open_pages):
    """It only goes to the next page if the fingers were still fast when they were lifted."""
    pages = open_pages()
    touch(pages)
    scroll(pages, [20] * 4)
    pages.editor.page.wait_for_timeout(200)
    lift(pages)
    pages.editor.page.wait_for_timeout(SWIPE_OVER_MS)
    pages.expect(1, 3)
    swipe(pages, [20] * 4)
    pages.expect(2, 3)


def test_swipes_right_after_each_other(open_pages):
    """The second one takes the pages from where they are."""
    pages = open_pages()
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    touch(pages)
    scroll(pages, FLICK)
    lift(pages)
    pages.editor.page.wait_for_timeout(30)
    pages.expect(2, 3)
    # All at once, since it's landing
    before, after = pages.editor.page.evaluate("""() => {
      const x = () => new DOMMatrix(getComputedStyle(strip).transform).e;
      const before = x();
      const { x: left, y: top } = board.getBoundingClientRect();
      const event = { x: left + 100, y: top + 100, dy: 0, time: performance.now() };
      sidebox.onscroll({ ...event, phase: 'start', dx: CLAIM_PX + 1 });
      return [before, x()];
    }""")
    assert before > -2 * 720  # it hadn't landed
    assert after == pytest.approx(before, abs=15)
    scroll(pages, FLICK)
    lift(pages)
    pages.editor.page.wait_for_timeout(SWIPE_OVER_MS)
    pages.expect(3, 3)


def test_swipe_right_after_a_click(open_pages):
    """The pages follow the fingers at once, and the slide doesn't go on against them."""
    pages = open_pages()
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    pages.tab(3).click()
    pages.editor.page.wait_for_timeout(80)
    touch(pages)
    # The first ones are too short for a swipe. After that, it's only the fingers that move the page
    x = pages.editor.page.evaluate("""async () => {
      const seen = [];
      for (let i = 0; i < 8; i++) {
        sidebox.onscroll({ phase: 'move', dx: -10, dy: 0, time: performance.now() });
        await new Promise((done) => requestAnimationFrame(done));
        seen.push(new DOMMatrix(getComputedStyle(strip).transform).e);
      }
      return seen.slice(3);
    }""")
    steps = [after - before for before, after in itertools.pairwise(x)]
    assert steps == [pytest.approx(steps[0], abs=1)] * 4
    assert steps[0] > 0


def test_pages_move_along(open_pages):
    """The next one comes in, and goes away again if the swipe was too short."""
    pages = open_pages()
    pages.editor.click(GITHUB_NAME)
    lock = pages.editor.place(LOCK_NAME)
    expect(lock).to_have_count(0)
    left = pages.editor.place("Clock").bounding_box()["x"]
    touch(pages)
    scroll(pages, [10] * 5)
    expect(lock).to_have_count(1)
    # Without the first bit, which could still have been something else than a swipe
    assert left - 50 < pages.editor.place("Clock").bounding_box()["x"] < left - 30
    pages.editor.page.wait_for_timeout(200)
    lift(pages)
    pages.editor.page.wait_for_timeout(SWIPE_OVER_MS)
    expect(lock).to_have_count(0)
    assert pages.editor.place("Clock").bounding_box()["x"] == left
    pages.expect(1, 3)
    expect(pages.editor.settings.locator("h2")).to_have_text(GITHUB_NAME)


def test_widgets_are_in_their_places_when_a_page_slides_in(open_pages):
    pages = open_pages({"widgets": [LOCK, CLOCK | {"page": 1}]})
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    touch(pages)
    scroll(pages, [40])
    assert running_animations(pages, "Clock") == []


def running_animations(pages: Pages, name: str) -> list[str]:
    return pages.editor.place(name).evaluate("""(place) => place
      .getAnimations({ subtree: true })
      .filter(({ playState }) => playState !== 'finished')
      .map((each) => each.animationName ?? each.transitionProperty)""")


def test_swipe_past_the_last_page(open_pages):
    pages = open_pages()
    swipe(pages, back(FLICK))
    pages.expect(1, 3)
    pages.tab(3).click()
    swipe(pages, FLICK)
    pages.expect(3, 3)


def test_scrolling_that_is_no_swipe(open_pages):
    """Up or down, with only one page, and while a widget is held."""
    pages = open_pages()
    swipe(pages, FLICK, dy=100)
    pages.expect(1, 3)
    pages.editor.press("Clock")
    swipe(pages, FLICK)
    pages.mouse.up()
    pages.expect(1, 3)
    pages.editor.mac(f"mac.state.layout = {json.dumps({'widgets': [CLOCK]})}")
    swipe(pages, FLICK)
    pages.expect(1, 1)


# --- Changing a page ----------------------------------------------------------------------------


def test_moving_a_widget_leaves_the_other_pages_alone(open_pages):
    """Also what's in the same place there."""
    pages = open_pages()
    pages.tab(2).click()
    pages.editor.drop(LOCK_NAME, 24, 234)
    assert pages.editor.file == {
        "widgets": [CLOCK, GITHUB, LOCK | {"page": 1, "y": 234}, CLAUDE | {"page": 2}]
    }
    pages.editor.place(LOCK_NAME).focus()
    pages.editor.page.keyboard.press("ArrowUp")
    pages.editor.page.keyboard.press("ArrowUp")
    assert pages.file == {"clock": 0, "github": 0, "macro": 1, "claude": 2}
    assert set(pages.editor.shown()) == {LOCK_NAME}


def test_new_widgets_go_on_the_page_on_the_screen(open_pages):
    pages = open_pages()
    pages.tab(2).click()
    pages.editor.row("Mute").focus()
    pages.editor.page.keyboard.press("Enter")
    pages.editor.drag_row("Slack", 360, 500)
    pages.mouse.up()
    assert pages.file == {
        "clock": 0, "github": 0, "macro": 1, "claude": 2, "mute": 1, "slack": 1,
    }  # fmt: skip


def test_new_widget_in_the_place_of_another(open_pages):
    """It also gets its place in the file."""
    pages = open_pages(FULL)
    pages.editor.drag_row("Slack", 640, 640)
    pages.mouse.up()
    before = [w["type"] for w in FULL["widgets"]]
    after = [w["type"] for w in pages.editor.file["widgets"]]
    assert after == ["slack" if kind == "github" else kind for kind in before]


def test_library_delete_is_for_the_page_on_the_screen(open_pages):
    pages = open_pages({"widgets": [CLOCK, CLOCK | {"name": "second", "page": 1}]})
    pages.tab(2).click()
    pages.editor.row("Clock").focus()
    pages.editor.page.keyboard.press("Delete")
    assert pages.file == {"clock": 0}
    pages.expect(2, 2)  # it stays open, now that it's empty
    pages.editor.page.keyboard.press("Delete")  # not the one that can't be seen
    assert pages.file == {"clock": 0}


# --- To another page ----------------------------------------------------------------------------


def test_drop_on_a_small_page(open_pages):
    """There it goes wherever there's room, and the page opens."""
    pages = open_pages()
    pages.hold_over("Clock", pages.tab(2))
    expect(pages.tab(2)).to_have_class("page target")
    expect(pages.editor.message).to_contain_text("Let go to put it on page 2")
    pages.mouse.up()
    pages.expect(2, 3)
    assert pages.file == {"clock": 1, "github": 0, "macro": 1, "claude": 2}
    assert set(pages.editor.shown()) == {"Clock", LOCK_NAME}


def test_hold_over_a_small_page_to_choose_the_place(open_pages):
    pages = open_pages()
    pages.hold_over(GITHUB_NAME, pages.tab(2))
    pages.editor.page.wait_for_timeout(OPENS_MS)
    pages.expect(2, 3)
    pages.mouse.move(*pages.editor.point(334, 334), steps=5)
    pages.mouse.up()
    assert GITHUB | {"page": 1, "x": 304, "y": 304} in pages.editor.file["widgets"]


def test_escape_goes_back_to_the_first_page(open_pages):
    pages = open_pages()
    pages.hold_over(GITHUB_NAME, pages.tab(3))
    pages.editor.page.wait_for_timeout(OPENS_MS)
    pages.expect(3, 3)
    pages.editor.page.keyboard.press("Escape")
    pages.mouse.up()
    pages.expect(1, 3)
    assert pages.editor.saves == []


def test_hold_over_the_button_for_a_new_page(open_pages):
    """It opens one, and letting go puts the widget there. Not on yet another one."""
    pages = open_pages(DEFAULT_LAYOUT)
    pages.hold_over("Clock", pages.add)
    pages.editor.page.wait_for_timeout(OPENS_MS)
    pages.expect(2, 2)
    expect(pages.editor.message).to_have_text("Let go to put it on page 2.")
    pages.mouse.up()
    pages.expect(2, 2)
    assert pages.file["clock"] == 1


@pytest.mark.parametrize("cancel", ["Escape", "a file change", "nowhere to land"])
def test_canceling_after_it_opened_a_new_page(open_pages, cancel):
    """The new page is gone again."""
    pages = open_pages(DEFAULT_LAYOUT)
    pages.hold_over(GITHUB_NAME, pages.add)
    pages.editor.page.wait_for_timeout(OPENS_MS)
    pages.expect(2, 2)
    if cancel == "Escape":
        pages.editor.page.keyboard.press("Escape")
    elif cancel == "a file change":
        pages.editor.mac(f"mac.state.layout = {json.dumps({'widgets': [CLOCK]})}")
    else:
        pages.move_to(pages.tab(1))  # where it's from, which has no room for it next to itself
        row = pages.editor.page.locator("#pages").bounding_box()
        pages.mouse.move(row["x"] - 9, row["y"] + 20)
    pages.mouse.up()
    pages.expect(1, 1)
    assert pages.editor.saves == []


def test_near_miss_of_a_small_page(open_pages):
    """It doesn't take the widget off the screen."""
    pages = open_pages()
    box = pages.tab(2).bounding_box()
    pages.hold_over("Clock", pages.tab(2))
    pages.mouse.move(box["x"] + 20, box["y"] + box["height"] + 10)
    expect(pages.editor.message).to_contain_text("Drop it on one of the pages")
    pages.mouse.up()
    pages.expect(1, 3)
    assert pages.editor.saves == []


def test_back_to_the_first_page_has_no_number(open_pages):
    """So a layout with one page is the same as before there were pages."""
    pages = open_pages()
    pages.tab(2).click()
    pages.drop_on(LOCK_NAME, pages.tab(1))
    [lock] = [w for w in pages.editor.file["widgets"] if w["type"] == "macro"]
    assert "page" not in lock


def test_no_room_on_the_other_page(open_pages):
    pages = open_pages(FULL)
    pages.tab(2).click()
    pages.hold_over(LOCK_NAME, pages.tab(1))
    expect(pages.editor.message).to_have_text("There\u2019s no room for it on page 1.")
    pages.mouse.up()
    pages.expect(2, 2)
    assert pages.editor.saves == []


def test_from_the_library_to_a_small_page(open_pages):
    pages = open_pages()
    pages.editor.row("Mute").hover()
    pages.mouse.down()
    pages.move_to(pages.tab(3))
    pages.mouse.up()
    assert pages.file["mute"] == 2
    pages.expect(3, 3)


# --- Adding, removing and moving pages ----------------------------------------------------------


def test_new_page(open_pages):
    """It's only in the file once there's something on it."""
    pages = open_pages(FULL)
    pages.add.click()
    pages.expect(3, 3)
    assert pages.editor.shown() == {}
    assert pages.editor.saves == []
    pages.editor.row("Mute").focus()
    pages.editor.page.keyboard.press("Enter")
    assert pages.editor.file["widgets"][-1]["page"] == 2


def test_drop_on_the_button_for_a_new_page(open_pages):
    pages = open_pages(DEFAULT_LAYOUT)
    pages.drop_on("Clock", pages.add)
    pages.expect(2, 2)
    assert pages.file["clock"] == 1


def test_no_more_than_ten_pages(open_pages):
    pages = open_pages(TEN)
    pages.expect(1, 10)
    expect(pages.add).to_be_disabled()
    pages.hold_over("Clock", pages.add)
    expect(pages.editor.message).to_have_text("There can only be 10 pages.")
    pages.editor.page.wait_for_timeout(OPENS_MS)
    pages.mouse.up()
    pages.expect(1, 10)
    assert pages.editor.saves == []


def test_gap_in_the_pages(open_pages):
    """A page without widgets, between two that have some."""
    pages = open_pages({"widgets": [CLOCK, LOCK | {"page": 2}]})
    pages.expect(1, 3)
    pages.tab(2).click()
    assert pages.editor.shown() == {}
    pages.remove(2)
    pages.expect(2, 2)
    assert pages.file == {"clock": 0, "macro": 1}


def test_remove_a_page(open_pages):
    """With its widgets. The ones after it move up."""
    pages = open_pages()
    pages.tab(2).click()
    pages.remove(2)
    pages.expect(2, 2)
    assert pages.file == {"clock": 0, "github": 0, "claude": 1}
    expect(pages.editor.message).to_contain_text("Undo brings it back")
    pages.editor.run("undo")
    pages.expect(2, 3)
    assert pages.editor.file == THREE


def test_remove_an_empty_page(open_pages):
    pages = open_pages(DEFAULT_LAYOUT)
    pages.add.click()
    pages.remove(2)
    pages.expect(1, 1)
    assert pages.editor.saves == []


@pytest.mark.parametrize("removed, shown", [(1, 1), (3, 2)])
def test_remove_another_page(open_pages, removed, shown):
    """The one on the screen stays there, with its settings open."""
    pages = open_pages()
    pages.tab(2).click()
    pages.editor.click(LOCK_NAME)
    pages.remove(removed)
    pages.expect(shown, 2)
    assert set(pages.editor.shown()) == {LOCK_NAME}
    expect(pages.editor.settings.locator("h2")).to_have_text(LOCK_NAME)
    pages.editor.run("undo")
    pages.expect(removed, 3)  # what came back
    assert pages.editor.file == THREE


def test_cross_is_only_on_the_page_under_the_pointer(open_pages):
    pages = open_pages()
    pages.tab(2).hover()
    for number, opacity in ((1, "0"), (2, "1"), (3, "0")):
        expect(pages.cross(number)).to_have_css("opacity", opacity)
    pages.mouse.move(*pages.editor.point(360, 360))
    expect(pages.cross(2)).to_have_css("opacity", "0")


def drag_page(pages, source, target) -> None:
    source, target = source.bounding_box(), target.bounding_box()
    pages.mouse.move(source["x"] + 20, source["y"] + 20)
    pages.mouse.down()
    pages.mouse.move(target["x"] + 13, target["y"] + 20, steps=8)


def test_drag_a_page_to_another_place(open_pages):
    """The one on the screen stays there."""
    pages = open_pages()
    drag_page(pages, pages.tab(3), pages.tab(1))
    pages.mouse.up()
    assert pages.file == {"clock": 1, "github": 1, "macro": 2, "claude": 0}
    pages.expect(2, 3)
    assert set(pages.editor.shown()) == {"Clock", GITHUB_NAME}
    pages.tab(1).focus()
    pages.editor.page.keyboard.press("Enter")  # the click after the drag was no click, this is one
    pages.expect(1, 3)


def test_dropped_page_is_in_its_place(open_pages):
    """Right away: the row has the new order then, so nothing has to move anymore."""
    pages = open_pages()
    pages.editor.page.emulate_media(reduced_motion="no-preference")
    drag_page(pages, pages.tab(3), pages.tab(1))
    pages.mouse.up()
    moving = pages.editor.page.locator("#pages").evaluate(
        "(row) => row.getAnimations({ subtree: true }).map((each) => each.transitionProperty)"
    )
    assert "transform" not in moving


@pytest.mark.parametrize("cancel", ["Escape", "a file change"])
def test_cancel_dragging_a_page(open_pages, cancel):
    pages = open_pages()
    drag_page(pages, pages.tab(3), pages.tab(1))
    expect(pages.editor.page.locator(".page-item.moving")).to_have_count(1)
    if cancel == "Escape":
        pages.editor.page.keyboard.press("Escape")
    else:
        pages.editor.mac(f"mac.state.layout = {json.dumps({'widgets': THREE['widgets'][1:]})}")
    expect(pages.editor.page.locator(".page-item.moving")).to_have_count(0)
    pages.mouse.up()
    pages.expect(1, 3)
    assert pages.editor.saves == []


def test_remove_a_page_with_the_keyboard(open_pages):
    """The focus stays with the pages. The last one can't be removed."""
    pages = open_pages()
    pages.tab(3).focus()
    pages.editor.page.keyboard.press("Enter")
    pages.editor.page.keyboard.press("Delete")
    pages.expect(2, 2)
    expect(pages.tab(2)).to_be_focused()
    expect(pages.tab(2)).to_have_accessible_name("Page 2 of 2, 1 widget. Delete removes it.")
    pages.editor.page.keyboard.press("Delete")
    pages.editor.page.keyboard.press("Delete")
    pages.expect(1, 1)
    expect(pages.tab(1)).to_have_accessible_name("Page 1 of 1, 2 widgets")
    assert pages.file == {"clock": 0, "github": 0}


def test_undo_goes_to_the_page_that_changed(open_pages):
    pages = open_pages()
    pages.editor.drop(GITHUB_NAME, 304, 304)
    pages.tab(3).click()
    pages.editor.run("undo")
    pages.expect(1, 3)


def test_page_stays_without_its_last_widget(open_pages):
    """Also if it was there before the file changed."""
    pages = open_pages()
    pages.tab(3).click()
    pages.editor.mac(f"mac.state.layout = {json.dumps({'widgets': THREE['widgets'][1:]})}")
    pages.editor.place(CLAUDE_NAME).focus()
    pages.editor.page.keyboard.press("Delete")
    assert pages.file == {"github": 0, "macro": 1}
    pages.expect(3, 3)


def test_reset_leaves_one_page(open_pages):
    pages = open_pages()
    pages.tab(3).click()
    pages.editor.run("reset")
    pages.expect(1, 1)
    assert pages.editor.file == DEFAULT_LAYOUT


def test_mistake_in_the_file(open_pages):
    """The pages can still be looked at, but not changed."""
    pages = open_pages()
    pages.editor.mac("mac.state.error = 'not valid JSON'")
    pages.tab(2).click()
    pages.expect(2, 3)
    expect(pages.add).to_be_disabled()
    expect(pages.cross(2)).to_have_count(0)
