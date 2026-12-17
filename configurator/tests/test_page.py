"""The editor page, in a real browser with real mouse and keyboard input.

tools/check.sh runs these in WebKit, which is what the app uses. The page talks to a fake
Mac (fake_mac.py), so nothing here touches the real layout file.
"""

import base64
import json
import re
import struct

import pytest
from fake_mac import DEFAULT_LAYOUT, LOOK, PAGE, open_page
from playwright.sync_api import Page, expect
from sidebox_host.layout_file import check

expect.set_options(timeout=2000)

SMALLEST = {"width": 860, "height": 466}  # as in configurator/mac/EditorWindow.swift
SETTLE_MS = 300  # more than the page waits before the other widgets move


class Editor:
    """The page with a layout, and what one can do with it. Positions are in board pixels."""

    def __init__(self, page: Page, layout: dict, **state) -> None:
        self.page = page
        self.errors: list[str] = []
        page.set_default_timeout(2000)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        open_page(page, layout, **state)

    def settle(self) -> None:
        """Wait until the page has heard back from the Mac."""
        self.page.evaluate("new Promise((done) => setTimeout(done, 50))")

    # What the page shows

    def place(self, name: str):
        return self.page.locator(f'.place[aria-label^="{name}:"]')

    def shown(self) -> dict[str, tuple]:
        """Where each widget is: {name: (x, y)}."""
        return self.page.evaluate("""() => Object.fromEntries(
          [...document.querySelectorAll('.place')].map((place) => {
            const { e, f } = new DOMMatrix(getComputedStyle(place).transform);
            return [place.ariaLabel.split(':')[0], [Math.round(e), Math.round(f)]];
          }))""")

    def row(self, name: str):
        """A widget in the library."""
        return self.page.locator(f'.row[aria-label^="{name}:"]')

    def rows(self, selector: str = ".row") -> list[str]:
        """The names of the widgets in the library, from top to bottom."""
        return self.page.locator(f"{selector}:visible .name").all_text_contents()

    @property
    def on_screen(self) -> set[str]:
        """The ones that the library says are on the screen."""
        return set(self.rows(".row.on"))

    @property
    def message(self):
        return self.page.locator("#message")

    @property
    def settings(self):
        return self.page.locator("#settings")

    def switch(self, label: str):
        return self.settings.get_by_role("switch", name=label, exact=True)

    def button(self, label: str):
        return self.settings.get_by_role("button", name=label, exact=True)

    @property
    def menu(self):
        """The one for the workspace of a Slack button."""
        return self.settings.get_by_role("combobox", name="Workspace to open")

    def offered(self) -> list[str]:
        return self.menu.locator("option").all_text_contents()

    # What the app shows around it

    def expect_status(self, status: str) -> None:
        self.page.wait_for_function("(status) => mac.shown.status === status", arg=status)

    @property
    def commands(self) -> list[str]:
        """The ones that can be clicked."""
        self.settle()
        return self.page.evaluate("mac.shown.commands")

    # How the app's window looks

    def look(self, **changes) -> None:
        """Tell the page that something about it is different now."""
        self.page.evaluate("(look) => { sidebox.look = look; sidebox.onlook(); }", LOOK | changes)

    def style(self, selector: str, name: str) -> str:
        return self.page.locator(selector).evaluate(
            "(element, name) => getComputedStyle(element)[name]", name
        )

    # What was saved

    @property
    def saves(self) -> list[dict]:
        self.settle()
        return self.page.evaluate("mac.saves")

    @property
    def file(self) -> dict:
        self.settle()
        return self.page.evaluate("mac.state.layout")

    # What the user does

    def point(self, x: float, y: float) -> tuple[float, float]:
        box = self.page.locator("#board").bounding_box()
        scale = box["width"] / 720
        return box["x"] + x * scale, box["y"] + y * scale

    def press(self, name: str) -> tuple[float, float]:
        """Press a widget, 30px from its corner. Returns where that is."""
        x, y = self.shown()[name]
        self.page.mouse.move(*self.point(x + 30, y + 30))
        self.page.mouse.down()
        return x + 30, y + 30

    def click(self, name: str) -> None:
        self.press(name)
        self.page.mouse.up()

    def drag(self, name: str, x: float, y: float, steps: int = 5) -> None:
        """Drag a widget to (x, y), and hold it there."""
        self.press(name)
        self.page.mouse.move(*self.point(x + 30, y + 30), steps=steps)

    def drop(self, name: str, x: float, y: float, steps: int = 5) -> None:
        self.drag(name, x, y, steps)
        self.page.mouse.up()

    def drag_row(self, name: str, x: float, y: float) -> None:
        """Drag a widget out of the library, so that its middle is at (x, y)."""
        self.row(name).hover()
        self.page.mouse.down()
        self.page.mouse.move(*self.point(x, y), steps=5)

    def drag_to_library(self, name: str) -> None:
        self.press(name)
        self.page.mouse.move(100, 300, steps=5)

    def run(self, command: str) -> None:
        """Click one of the app's commands."""
        self.page.evaluate("(command) => sidebox.oncommand(command)", command)

    # What happens on the Mac

    def mac(self, script: str) -> None:
        """Change something there, and tell the page."""
        self.page.evaluate(f"{{ {script}; sidebox.onchange(); }}")
        self.settle()


@pytest.fixture
def open_editor(page: Page):
    editors = []

    def open_editor(layout: dict = DEFAULT_LAYOUT, **state) -> Editor:
        editors.append(Editor(page, layout, **state))
        return editors[-1]

    yield open_editor
    for editor in editors:
        assert editor.errors == []
        for save in editor.saves:
            check(save)  # the helper's rules: no overlaps, nothing off the screen, ...


def moved(layout: dict, positions: dict[tuple, tuple]) -> dict:
    """The layout with some widgets somewhere else: {(type, id): (x, y)}."""
    widgets = [
        widget | dict(zip("xy", positions[key], strict=True)) if key in positions else widget
        for widget in layout["widgets"]
        for key in [(widget["type"], widget.get("id"))]
    ]
    return layout | {"widgets": widgets}


def without(layout: dict, *keys: tuple) -> dict:
    widgets = [w for w in layout["widgets"] if (w["type"], w.get("id")) not in keys]
    return layout | {"widgets": widgets}


MIC, GITHUB = ("macro", "mic"), ("github", None)
SWAPPED = moved(DEFAULT_LAYOUT, {MIC: (584, 584), GITHUB: (164, 584)})
MIC_NAME, GITHUB_NAME = "Mute mic", "GitHub"
SLACK_NAME = "Slack"
LOCK_NAME = "Lock"  # not in the default layout


# --- Opening it ---------------------------------------------------------------------------------


def test_opened_without_the_app(page: Page):
    """A double click on index.html: it says what it's for, and nothing else."""
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(PAGE)
    expect(page.locator("body")).to_have_text(re.compile("only works in the Mac app"))
    page.keyboard.press("Delete")
    page.mouse.click(300, 300)
    page.wait_for_timeout(1100)  # the clocks tick once a second
    assert errors == []


def test_opening_it_saves_nothing(open_editor):
    editor = open_editor()
    editor.page.wait_for_timeout(SETTLE_MS)
    assert editor.saves == []
    editor.expect_status("Connected")


def test_widgets_dont_react_to_touches(open_editor):
    editor = open_editor()
    editor.page.mouse.click(*editor.point(556, 438))  # play/pause
    expect(editor.page.locator(".place .player")).to_have_class("widget player playing")


# --- Dragging -----------------------------------------------------------------------------------


def test_drag_moves_the_others_and_saves(open_editor):
    editor = open_editor()
    editor.drag(MIC_NAME, 590, 570)
    expect(editor.page.locator("#slot")).to_have_class("slot on")
    editor.page.wait_for_timeout(SETTLE_MS)
    assert editor.shown()[GITHUB_NAME] == [164, 584]  # already out of the way
    assert editor.saves == []  # but not before it's dropped
    editor.page.mouse.up()
    assert editor.saves == [SWAPPED]
    expect(editor.page.locator("#slot")).to_have_class("slot")
    editor.expect_status("Updating…")
    editor.expect_status("Connected")


def test_letting_go_very_quickly(open_editor):
    """Faster than the others would move out of the way, with a single move in between."""
    editor = open_editor()
    editor.drop(MIC_NAME, 590, 570, steps=1)
    assert editor.saves == [SWAPPED]


# Above it, below it, on the settings, and off the window
@pytest.mark.parametrize("at", [(300, -60), (300, 760), (900, 300), (10_000, 10_000)])
def test_dropped_off_the_screen(open_editor, at):
    """Wherever that is, the widget is gone."""
    editor = open_editor()
    before = editor.shown()
    editor.drag(MIC_NAME, 590, 570)
    editor.page.wait_for_timeout(SETTLE_MS)
    editor.page.mouse.move(*editor.point(*at), steps=3)
    expect(editor.message).to_contain_text("Let go to take it off the screen")
    expect(editor.row(MIC_NAME)).to_have_class("row target")
    others = {name: at for name, at in before.items() if name != MIC_NAME}
    assert {name: at for name, at in editor.shown().items() if name != MIC_NAME} == others
    assert editor.saves == []
    editor.page.mouse.up()
    assert editor.shown() == others
    assert editor.file == without(DEFAULT_LAYOUT, MIC)
    expect(editor.message).not_to_contain_text("Let go")
    editor.run("undo")
    assert editor.file == DEFAULT_LAYOUT


def test_quickly_dropped_off_the_screen(open_editor):
    editor = open_editor()
    editor.drop(MIC_NAME, 300, -200, steps=1)
    assert editor.file == without(DEFAULT_LAYOUT, MIC)


def test_dropped_just_off_the_edge(open_editor):
    """That's still meant for the screen."""
    editor = open_editor()
    editor.press(MIC_NAME)
    editor.page.mouse.move(*editor.point(640, 735), steps=5)
    editor.page.mouse.up()
    assert editor.saves == [SWAPPED]


def test_escape_off_the_screen(open_editor):
    editor = open_editor()
    before = editor.shown()
    editor.drag(MIC_NAME, 900, 300)
    expect(editor.message).to_contain_text("Let go")
    editor.page.keyboard.press("Escape")
    editor.page.mouse.up()
    assert editor.shown() == before
    assert editor.saves == []


def test_escape_cancels_a_drag(open_editor):
    editor = open_editor()
    before = editor.shown()
    editor.drag(MIC_NAME, 590, 570)
    editor.page.wait_for_timeout(SETTLE_MS)
    editor.page.keyboard.press("Escape")
    assert editor.shown() == before
    editor.page.mouse.move(*editor.point(300, 300))  # the button is still down
    editor.page.mouse.up()
    editor.page.wait_for_timeout(SETTLE_MS)
    assert editor.shown() == before
    assert editor.saves == []
    editor.drop(MIC_NAME, 590, 570)  # and the next one works
    assert editor.saves == [SWAPPED]


@pytest.mark.parametrize("event", ["pointercancel", "lostpointercapture"])
def test_cancelled_drag(open_editor, event):
    editor = open_editor()
    before = editor.shown()
    editor.drag(MIC_NAME, 590, 570)
    # The only one that isn't real input: a mouse can't cancel
    editor.page.evaluate(
        """(type) => document.querySelector('.held').dispatchEvent(
             new PointerEvent(type, { bubbles: true, pointerId: drag.pointer }))""",
        event,
    )
    editor.page.mouse.up()
    editor.page.wait_for_timeout(SETTLE_MS)
    assert editor.shown() == before
    assert editor.saves == []


def test_release_that_got_lost(open_editor):
    """The next press starts over, instead of being stuck with the widget from before."""
    editor = open_editor()
    editor.drag(GITHUB_NAME, 300, 300)
    editor.page.evaluate(
        """(label) => document.querySelector(`.place[aria-label^="${label}"]`).dispatchEvent(
             new PointerEvent('pointerdown', { bubbles: true, pointerId: drag.pointer }))""",
        MIC_NAME,
    )
    expect(editor.page.locator(".held")).to_have_count(0)
    editor.page.mouse.up()
    assert editor.saves == []


def test_other_buttons_dont_drag(open_editor):
    editor = open_editor()
    editor.page.mouse.move(*editor.point(194, 614))
    editor.page.mouse.down(button="right")
    editor.page.mouse.move(*editor.point(620, 614), steps=5)
    editor.page.mouse.up(button="right")
    assert editor.saves == []


def test_no_room(open_editor):
    """The player is so wide that the rail only fits left or right of it, not in the middle."""
    editor = open_editor()
    before = editor.shown()
    editor.drop("Volume rail", 304, 24)
    expect(editor.message).to_contain_text("no room for it here")
    assert editor.shown() == before
    assert editor.saves == []


def test_smaller_window(open_editor):
    editor = open_editor()
    before = editor.page.evaluate("board.style.transform")
    editor.page.set_viewport_size(SMALLEST)
    editor.page.wait_for_function("(before) => board.style.transform !== before", arg=before)
    editor.drop(MIC_NAME, 590, 570)
    assert editor.saves == [SWAPPED]


# --- The window around it -----------------------------------------------------------------------


@pytest.mark.parametrize("size", [{"width": 1258, "height": 878}, SMALLEST])
@pytest.mark.parametrize("title_bar", [52, 0])  # it's gone in fullscreen
def test_sidebars_and_the_title_bar(open_editor, size, title_bar):
    """They are as wide as the app says, and what scrolls in them starts below the title bar."""
    editor = open_editor()
    editor.page.set_viewport_size(size)
    editor.look(titleBar=title_bar, left=250, right=220)
    editor.settle()
    library = editor.page.locator(".library").bounding_box()
    settings = editor.page.locator(".settings").bounding_box()
    device = editor.page.locator("#device").bounding_box()
    assert library["x"] + library["width"] == 250
    assert (settings["x"], settings["y"]) == (size["width"] - 220, 0)
    assert library["y"] == size["height"] - library["y"] - library["height"] > 0
    for scroller in editor.page.locator(".scroller").all():
        box = scroller.bounding_box()
        assert title_bar <= box["y"] <= title_bar + 16
        assert box["y"] + box["height"] <= size["height"]
    assert title_bar < device["y"] < title_bar + 24
    assert device["x"] > 250 and device["x"] + device["width"] < settings["x"]


def test_scrolled_up_to_the_title_bar(open_editor):
    """Rows end below the title bar, and the one with the focus is never in the part that fades."""
    editor = open_editor()
    editor.page.set_viewport_size(SMALLEST)
    editor.row(LOCK_NAME).scroll_into_view_if_needed()
    visible = """([x, y]) => document.elementFromPoint(x, y)?.closest('.row') !== null"""
    assert not editor.page.evaluate(visible, [60, 50])
    assert editor.page.evaluate(visible, [60, 80])
    for name in reversed(editor.rows()):
        editor.row(name).focus()
        assert editor.row(name).bounding_box()["y"] >= 52 + 7  # it fades over 8px


@pytest.mark.parametrize(("scheme", "red"), [("light", 255), ("dark", 100)])
def test_colors_of_the_system(open_editor, scheme, red):
    editor = open_editor(with_settings(github={"read": False}))
    editor.page.emulate_media(color_scheme=scheme)
    editor.click(GITHUB_NAME)
    names = ["window", "sidebar", "accent", "separator"]
    editor.look(
        colors={name: f"light-dark(rgb(255 {i} 0), rgb(100 {i} 0))" for i, name in enumerate(names)}
    )
    expect(editor.page.locator("body")).to_have_css("background-color", f"rgb({red}, 0, 0)")
    for sidebar in (".library", ".settings"):
        expect(editor.page.locator(sidebar)).to_have_css("background-color", f"rgb({red}, 1, 0)")
    expect(editor.switch("Unread")).to_have_css("background-color", f"rgb({red}, 2, 0)")
    assert f"rgb({red}, 3, 0)" in editor.style(".settings", "boxShadow")


def test_window_behind_another_one(open_editor):
    """The sidebars are dimmed until it's in front again."""
    editor = open_editor()
    editor.click(GITHUB_NAME)

    def looks() -> list[str]:
        return [
            editor.style(".library", "backgroundColor"),
            editor.style(".settings", "backgroundColor"),
            editor.style(".library", "color"),
            editor.style(".settings [role=switch] >> nth=0", "backgroundColor"),
            editor.style(".library", "boxShadow"),
        ]

    in_front = looks()
    editor.look(active=False)
    behind = looks()
    assert behind[:2] == ["rgb(243, 243, 243)"] * 2
    assert all(a != b for a, b in zip(in_front, behind, strict=True))
    editor.look(active=True)
    assert looks() == in_front


def test_more_contrast(open_editor):
    """The sidebars get a clear edge, also behind another window."""
    editor = open_editor()
    edge = """getComputedStyle(document.querySelector('.library'), '::after').boxShadow"""
    before = editor.page.evaluate(edge)
    editor.page.emulate_media(contrast="more")
    with_contrast = editor.page.evaluate(edge)
    assert with_contrast != before
    editor.look(active=False)
    assert editor.page.evaluate(edge) == with_contrast


def test_library_is_like_a_list_on_the_mac(open_editor):
    """No highlight under the pointer, and it stays an arrow."""
    editor = open_editor()
    row = f'.row[aria-label^="{LOCK_NAME}:"]'
    before = editor.style(row, "backgroundColor")
    editor.row(LOCK_NAME).hover()
    assert editor.style(row, "backgroundColor") == before
    assert editor.style(row, "cursor") == "default"


# --- Keyboard -----------------------------------------------------------------------------------


def test_arrow_keys(open_editor):
    editor = open_editor()
    editor.place(MIC_NAME).focus()
    editor.page.keyboard.press("ArrowRight")
    assert editor.shown()[MIC_NAME] == [304, 584]
    expect(editor.page.locator("#spoken")).to_have_text(f"{MIC_NAME}: column 5, row 9")
    editor.page.keyboard.press("ArrowLeft")
    editor.page.keyboard.press("ArrowUp")
    assert editor.shown()[MIC_NAME][1] < 584
    assert len(editor.saves) == 3
    expect(editor.place(MIC_NAME)).to_be_focused()


def test_arrow_key_with_no_room(open_editor):
    editor = open_editor()
    editor.place("Volume rail").focus()
    editor.page.keyboard.press("ArrowLeft")
    expect(editor.message).to_contain_text("no room for it that way")
    assert editor.saves == []


def test_clicked_widget_moves_with_the_arrow_keys(open_editor):
    editor = open_editor()
    editor.press(MIC_NAME)
    editor.page.mouse.up()
    editor.page.keyboard.press("ArrowRight")
    assert editor.shown()[MIC_NAME] == [304, 584]


def test_everything_can_be_reached_with_tab(open_editor):
    """And it's visible where the focus is. WebKit skips buttons by default."""
    editor = open_editor(SWAPPED)
    seen = []
    names = editor.rows()
    for _ in range(len(names) + len(DEFAULT_LAYOUT["widgets"])):
        editor.page.keyboard.press("Tab")
        seen.append(
            editor.page.evaluate("""() => {
              const element = document.activeElement;
              const { outlineStyle } = getComputedStyle(element);
              const ring = getComputedStyle(element, '::after').borderTopColor;
              const visible = outlineStyle !== 'none' || ring === 'rgb(61, 155, 255)';
              return [element.ariaLabel.split(/[:.]/)[0], visible];
            }""")
        )
    assert seen == [[name, True] for name in [*names, *editor.shown()]]


# --- The library --------------------------------------------------------------------------------


def test_library_has_every_widget(open_editor):
    editor = open_editor({"widgets": []})
    widgets = editor.page.evaluate("[...libraryRows.values()].map(({ widget }) => widget)")
    types = [widget["type"] for widget in widgets if widget["type"] != "macro"]
    assert sorted([*types, "macro"]) == sorted(editor.page.evaluate("Object.keys(WIDGETS)"))
    macros = [widget["id"] for widget in widgets if widget["type"] == "macro"]
    assert macros == editor.page.evaluate("Object.keys(MACROS)")
    for widget in DEFAULT_LAYOUT["widgets"]:  # in the right size
        assert {name: value for name, value in widget.items() if name not in "xy"} in widgets


def test_library_rows_never_move(open_editor):
    """Whatever is on the screen, and all texts fit on one line."""
    editor = open_editor({"widgets": []})
    names = editor.rows()
    assert names and editor.on_screen == set()
    lines = """(all) => all.map((text) => {
      const range = document.createRange();
      range.selectNodeContents(text);
      return range.getClientRects().length;
    })"""
    texts = editor.page.locator(".row .name, .row .note")
    assert texts.evaluate_all(lines) == [1] * 2 * len(names)
    assert "" not in texts.all_text_contents()
    boxes = [editor.row(name).bounding_box() for name in names]
    editor.mac(f"mac.state.layout = {json.dumps(DEFAULT_LAYOUT)}")
    assert editor.rows() == names
    assert editor.on_screen == set(editor.shown())
    assert [editor.row(name).bounding_box() for name in names] == boxes


def test_library_says_what_is_on_the_screen(open_editor):
    """Also to a screen reader."""
    editor = open_editor()
    expect(editor.row("Clock").locator(".note")).to_have_text("On the screen")
    expect(editor.row("Clock")).to_have_accessible_name(
        "Clock: on the screen. Enter adds another one, Delete takes it off the screen."
    )
    expect(editor.row(LOCK_NAME).locator(".note")).to_have_text("Locks the Mac")
    expect(editor.row(LOCK_NAME)).to_have_accessible_name(
        "Lock: not on the screen. Locks the Mac. Enter puts it on the screen."
    )


def test_library_previews_fit(open_editor):
    """The whole widget is in its preview, in the middle."""
    editor = open_editor({"widgets": []})
    for name in editor.rows():
        box = editor.row(name).locator(".preview").bounding_box()
        widget = editor.row(name).locator(".preview > .widget").bounding_box()
        for at, size in (("x", "width"), ("y", "height")):
            before = widget[at] - box[at]
            after = box[size] - widget[size] - before
            assert before >= 5 and before == pytest.approx(after, abs=0.1)


def test_library_in_a_small_window(open_editor):
    """It scrolls to the row that a widget will go to."""
    editor = open_editor()
    before = editor.on_screen
    editor.page.set_viewport_size(SMALLEST)
    row = editor.row("Screenshot")
    expect(row).not_to_be_in_viewport()
    editor.drag_to_library("Screenshot")
    expect(row).to_be_in_viewport(ratio=1)
    expect(row).to_have_class("row target")
    editor.page.mouse.up()
    assert editor.on_screen == before - {"Screenshot"}


def test_take_off_and_put_back(open_editor):
    editor = open_editor()
    before = editor.on_screen
    editor.drag_to_library("Clock")
    expect(editor.page.locator("#library")).to_have_class("library target")
    expect(editor.row("Clock")).to_have_class("row target")
    assert editor.on_screen == before - {"Clock"}  # already shows how it will be
    assert editor.saves == []
    editor.page.mouse.up()
    assert editor.file == without(DEFAULT_LAYOUT, ("clock", None))
    assert "Clock" not in editor.shown()
    expect(editor.page.locator("#library")).to_have_class("library")
    expect(editor.row("Clock")).to_have_class("row")

    editor.drag_row("Clock", 290, 115)
    expect(editor.page.locator("#slot")).to_have_class("slot on")
    assert len(editor.saves) == 1
    editor.page.mouse.up()
    assert editor.on_screen == before
    assert editor.shown()["Clock"] == [164, 24]
    by_type = sorted(editor.file["widgets"], key=lambda widget: json.dumps(widget, sort_keys=True))
    assert by_type == sorted(
        DEFAULT_LAYOUT["widgets"], key=lambda widget: json.dumps(widget, sort_keys=True)
    )

    editor.run("undo")
    editor.run("undo")
    assert editor.file == DEFAULT_LAYOUT
    assert editor.on_screen == before


def test_quickly_dropped_on_the_library(open_editor):
    editor = open_editor()
    editor.press(MIC_NAME)
    editor.page.mouse.move(100, 300)
    editor.page.mouse.up()
    assert editor.file == without(DEFAULT_LAYOUT, MIC)


def test_new_widget_takes_the_place_of_one_with_the_same_size(open_editor):
    """The default layout is full."""
    editor = open_editor()
    before = editor.on_screen
    editor.drag_row(LOCK_NAME, 230, 650)
    expect(editor.row(MIC_NAME)).to_have_class("row")
    editor.page.mouse.up()
    lock = {"type": "macro", "id": "lock", "x": 164, "y": 584, "w": 112, "h": 112}
    assert editor.file["widgets"] == [
        lock if widget.get("id") == "mic" else widget for widget in DEFAULT_LAYOUT["widgets"]
    ]
    assert editor.on_screen == before - {MIC_NAME} | {LOCK_NAME}


def test_new_widget_replaces_the_one_under_the_pointer(open_editor):
    """Also near the edge of that one. Where the row was pressed doesn't matter."""
    editor = open_editor()
    before = editor.on_screen
    editor.row(LOCK_NAME).scroll_into_view_if_needed()
    box = editor.row(LOCK_NAME).bounding_box()
    editor.page.mouse.move(box["x"] + 2, box["y"] + box["height"] / 2)
    editor.page.mouse.down()
    editor.page.mouse.move(*editor.point(255, 640), steps=5)
    editor.page.mouse.up()
    assert editor.shown()[LOCK_NAME] == [164, 584]
    assert editor.on_screen == before - {MIC_NAME} | {LOCK_NAME}


def test_new_widget_with_no_room(open_editor):
    editor = open_editor()
    before = editor.on_screen
    editor.drag_row(LOCK_NAME, 430, 360)  # on the player
    expect(editor.message).to_contain_text("no room for it here")
    editor.page.mouse.up()
    assert editor.saves == []
    assert editor.on_screen == before
    assert LOCK_NAME not in editor.shown()


def test_the_others_make_room_for_a_new_widget(open_editor):
    editor = open_editor(without(DEFAULT_LAYOUT, GITHUB))
    before = editor.on_screen
    editor.drag_row(LOCK_NAME, 220, 640)
    editor.page.mouse.up()
    assert editor.shown()[LOCK_NAME] == [164, 584]
    assert MIC_NAME in editor.shown()  # not replaced, since there is a gap
    assert editor.on_screen == before | {LOCK_NAME}


def test_changed_my_mind_about_a_new_widget(open_editor):
    editor = open_editor()
    before = editor.on_screen
    editor.drag_row(LOCK_NAME, 220, 640)
    expect(editor.row(MIC_NAME)).to_have_class("row")
    editor.page.keyboard.press("Escape")
    assert editor.on_screen == before
    editor.page.mouse.up()

    editor.drag_row(LOCK_NAME, 220, 640)
    editor.page.mouse.move(100, 400, steps=5)  # back into the library
    editor.page.mouse.up()
    assert editor.on_screen == before
    assert LOCK_NAME not in editor.shown()
    assert editor.saves == []


def test_library_from_the_keyboard(open_editor):
    editor = open_editor()
    before = editor.on_screen
    editor.row(LOCK_NAME).focus()
    editor.page.keyboard.press("Enter")
    expect(editor.message).to_contain_text("no room for it")
    editor.place(GITHUB_NAME).focus()
    editor.page.keyboard.press("Delete")
    assert editor.file == without(DEFAULT_LAYOUT, GITHUB)
    expect(editor.row(GITHUB_NAME)).to_be_focused()
    expect(editor.page.locator("#spoken")).to_have_text(f"{GITHUB_NAME}: taken off the screen")
    editor.row(LOCK_NAME).focus()
    editor.page.keyboard.press("Space")
    expect(editor.place(LOCK_NAME)).to_be_focused()
    assert editor.shown()[LOCK_NAME] == [584, 584]
    assert editor.on_screen == before - {GITHUB_NAME} | {LOCK_NAME}


def test_library_follows_the_file(open_editor):
    editor = open_editor()
    before = editor.on_screen
    editor.mac(f"mac.state.layout = {json.dumps(without(DEFAULT_LAYOUT, MIC))}")
    assert editor.on_screen == before - {MIC_NAME}
    editor.mac("mac.state.error = 'not valid JSON'")
    editor.drag_row(LOCK_NAME, 220, 640)
    editor.page.mouse.up()
    editor.row(LOCK_NAME).focus()
    editor.page.keyboard.press("Enter")
    assert editor.saves == []


def test_unknown_widgets_stay_on_the_screen(open_editor):
    """They aren't in the library, so there would be no way to put them back."""
    editor = open_editor(BY_HAND)
    editor.click("made-up")
    expect(editor.settings.get_by_role("button")).to_have_count(0)
    for x, y in ((-200, 300), (300, -60)):
        editor.drop("made-up", x, y)
        expect(editor.message).to_contain_text("can only be removed in the layout file")
    editor.place("made-up").focus()
    editor.page.keyboard.press("Backspace")
    expect(editor.message).to_contain_text("can only be removed in the layout file")
    assert editor.saves == []
    assert "made-up" in editor.shown()


# --- Settings -----------------------------------------------------------------------------------


def with_settings(**settings) -> dict:
    """The default layout, with settings for the GitHub button."""
    return DEFAULT_LAYOUT | {
        "widgets": [
            w | {"settings": settings} if w["type"] == "github" else w
            for w in DEFAULT_LAYOUT["widgets"]
        ]
    }


def badges(editor: Editor) -> list[str]:
    return editor.page.locator(".place .github .badge:visible").all_text_contents()


def test_github_badges(open_editor):
    editor = open_editor()
    assert badges(editor) == ["2", "6"]
    editor.click(GITHUB_NAME)
    unread, read = editor.switch("Unread"), editor.switch("Read, but not done")
    expect(unread).to_be_checked()
    read.click()
    expect(read).not_to_be_checked()
    assert badges(editor) == ["2"]
    assert editor.saves == [with_settings(show_read=False)]
    unread.click()
    assert badges(editor) == []
    assert editor.file == with_settings(show_read=False, show_unread=False)
    read.click()
    assert badges(editor) == ["6"]
    editor.run("undo")
    expect(read).not_to_be_checked()  # still selected
    assert badges(editor) == []
    assert editor.file == with_settings(show_read=False, show_unread=False)


CLAUDE_NAME = "Claude usage"


def usage(editor: Editor) -> list[str]:
    return editor.page.locator(".place .claude .usage-value").all_text_contents()


def test_claude_usage_left_or_used(open_editor):
    """The only switch that's off by default."""
    editor = open_editor()
    left, used = ["58%", "39%", "72%"], ["42%", "61%", "28%"]
    assert usage(editor) == left
    editor.click(CLAUDE_NAME)
    switch = editor.switch("Show usage consumed")
    expect(switch).to_have_accessible_description(re.compile("^Fill usage limit bars from 0%"))
    expect(switch).not_to_be_checked()
    switch.click()
    expect(switch).to_be_checked()
    assert usage(editor) == used
    claude = next(w for w in editor.file["widgets"] if w["type"] == "claude")
    assert claude["settings"] == {"show_used": True}
    switch.click()
    expect(switch).not_to_be_checked()
    assert usage(editor) == left
    claude = next(w for w in editor.file["widgets"] if w["type"] == "claude")
    assert claude["settings"] == {"show_used": False}


def test_settings_from_the_file(open_editor):
    editor = open_editor(with_settings(show_unread=False))
    assert badges(editor) == ["6"]
    editor.click(GITHUB_NAME)
    expect(editor.switch("Unread")).not_to_be_checked()
    editor.mac(f"mac.state.layout = {json.dumps(with_settings(show_read=False))}")
    expect(editor.switch("Unread")).to_be_checked()
    assert badges(editor) == ["2"]
    assert editor.saves == []


def test_moving_and_reset_keep_the_settings(open_editor):
    editor = open_editor(with_settings(show_read=False))
    editor.drop(GITHUB_NAME, 164, 570)
    assert badges(editor) == ["2"]
    editor.run("reset")
    assert editor.file == with_settings(show_read=False)


def test_which_widget_the_panel_is_for(open_editor):
    editor = open_editor()
    expect(editor.settings).to_have_text("Click a widget to see its settings.")
    editor.click("Clock")
    expect(editor.settings).to_contain_text("Clock")
    expect(editor.settings).to_contain_text("no settings")
    editor.click(GITHUB_NAME)
    editor.drop(MIC_NAME, 304, 570)  # a drag doesn't select
    expect(editor.settings).to_contain_text(GITHUB_NAME)
    expect(editor.page.locator(".selected")).to_have_count(1)
    editor.page.mouse.click(*editor.point(150, 400))  # between two widgets
    expect(editor.settings).to_have_text("Click a widget to see its settings.")
    expect(editor.page.locator(".selected")).to_have_count(0)


def test_take_off_button(open_editor):
    editor = open_editor(with_settings(show_read=False))
    button = editor.settings.get_by_role("button", name="Take off the screen")
    expect(button).to_have_count(0)
    editor.click(GITHUB_NAME)
    expect(editor.message).to_contain_text("Press Delete")
    button.click()
    assert editor.file == without(DEFAULT_LAYOUT, GITHUB)
    expect(editor.settings).to_have_text("Click a widget to see its settings.")
    expect(editor.row(GITHUB_NAME)).to_be_focused()
    editor.run("undo")
    assert editor.file == with_settings(show_read=False)  # with what was set
    editor.click("Clock")  # also without settings
    button.focus()
    editor.page.keyboard.press("Enter")
    assert "Clock" not in editor.shown()


def test_delete_works_for_the_selected_widget(open_editor):
    """Wherever the focus is, since the button in the settings says so."""
    editor = open_editor()
    editor.click(GITHUB_NAME)
    editor.switch("Unread").focus()
    editor.page.keyboard.press("Backspace")
    assert GITHUB_NAME not in editor.shown()
    editor.run("undo")
    expect(editor.row(GITHUB_NAME)).to_be_focused()
    editor.page.keyboard.press("Delete")
    assert GITHUB_NAME not in editor.shown()
    editor.page.keyboard.press("Delete")  # it's gone already
    assert len(editor.saves) == 3


def test_settings_from_the_keyboard(open_editor):
    editor = open_editor()
    editor.place(GITHUB_NAME).focus()
    editor.page.keyboard.press("Enter")
    expect(editor.switch("Unread")).to_be_focused()
    editor.page.keyboard.press("Tab")
    editor.page.keyboard.press("Space")
    assert editor.file == with_settings(show_read=False)
    expect(editor.switch("Read, but not done")).to_be_focused()
    editor.run("undo")
    assert editor.file == DEFAULT_LAYOUT
    editor.page.keyboard.press("Escape")
    expect(editor.place(GITHUB_NAME)).to_be_focused()


def test_no_settings_while_the_file_has_a_mistake(open_editor):
    editor = open_editor()
    editor.click(GITHUB_NAME)
    editor.mac("mac.state.error = 'not valid JSON'")
    expect(editor.switch("Unread")).to_be_disabled()
    expect(editor.settings.get_by_role("button")).to_be_disabled()
    editor.page.keyboard.press("Delete")
    assert editor.saves == []
    editor.mac("delete mac.state.error")
    expect(editor.switch("Unread")).to_be_enabled()


def test_settings_are_gone_once_its_off_the_screen(open_editor):
    editor = open_editor(with_settings(show_read=False))
    editor.click(GITHUB_NAME)
    editor.drag_to_library(GITHUB_NAME)
    editor.page.mouse.up()
    expect(editor.settings).to_have_text("Click a widget to see its settings.")
    editor.run("undo")
    assert editor.file == with_settings(show_read=False)
    expect(editor.switch("Read, but not done")).not_to_be_checked()
    editor.drag_to_library(GITHUB_NAME)
    editor.page.mouse.up()
    editor.drag_row(GITHUB_NAME, 640, 640)
    editor.page.mouse.up()
    assert badges(editor) == ["2", "6"]


def test_clicking_a_row_only_deselects(open_editor):
    """It's for a new widget, so it has nothing to do with the ones on the screen."""
    editor = open_editor()
    for name in (GITHUB_NAME, LOCK_NAME):
        editor.click(GITHUB_NAME)
        editor.row(name).click()
        expect(editor.settings).to_have_text("Click a widget to see its settings.")
        expect(editor.page.locator(".selected, .held")).to_have_count(0)
    assert editor.saves == []


def test_widget_that_goes_away_while_its_selected(open_editor):
    editor = open_editor()
    editor.click(GITHUB_NAME)
    editor.mac("mac.state.layout = { widgets: [] }")
    expect(editor.settings).to_have_text("Click a widget to see its settings.")


# --- The workspace of a Slack button ------------------------------------------------------------

CLUB, BAKERY = {"value": "T2", "label": "Robot Club"}, {"value": "T1", "label": "Night  Bakery"}
ANY = "Whichever is open"


def choices(*workspaces: dict) -> dict:
    return {"slack": {"workspace": workspaces}}


def slack(**fields) -> dict:
    return {"type": "slack", "x": 584, "y": 584, "w": 112, "h": 112, **fields}


def only(*widgets: dict) -> dict:
    return {"widgets": list(widgets)}


def test_choose_a_workspace(open_editor):
    editor = open_editor(only(slack()), choices=choices(CLUB, BAKERY))
    editor.click(SLACK_NAME)
    assert editor.offered() == [ANY, "Robot Club", "Night  Bakery"]
    expect(editor.menu).to_have_value("")
    editor.menu.select_option("Robot Club")
    assert editor.file == only(slack(settings={"workspace": "T2"}))
    editor.menu.select_option("T1")
    assert editor.file == only(slack(settings={"workspace": "T1"}))
    editor.run("undo")
    expect(editor.menu).to_have_value("T2")
    assert editor.file == only(slack(settings={"workspace": "T2"}))
    editor.menu.select_option(ANY)
    assert editor.file == only(slack(settings={}))
    editor.run("undo")
    editor.run("undo")
    assert editor.file == only(slack())
    expect(editor.menu).to_have_value("")


def test_each_slack_button_has_its_own_workspace(open_editor):
    first = slack(settings={"workspace": "T1", "by_hand": 1})
    second = slack(name="slack-2", x=24)
    editor = open_editor(only(first, second), choices=choices(CLUB, BAKERY))
    click_at(editor, second)
    expect(editor.menu).to_have_value("")
    editor.menu.select_option("Robot Club")
    changed = second | {"settings": {"workspace": "T2"}}
    assert editor.file == only(first, changed)
    click_at(editor, first)
    expect(editor.menu).to_have_value("T1")
    editor.menu.select_option(ANY)
    assert editor.file == only(first | {"settings": {"by_hand": 1}}, changed)


def test_icon_of_the_workspace(open_editor):
    robot, bread = {"icon": "data:,robot"}, {"icon": "data:,bread"}
    editor = open_editor(only(slack()), choices=choices(CLUB | robot, BAKERY | bread))
    icon = on_button(editor)
    editor.click(SLACK_NAME)
    expect(icon).to_be_hidden()
    editor.menu.select_option("Robot Club")
    expect(icon).to_have_css("background-image", 'url("data:,robot")')
    choose(editor, "Choose image…", picture(editor, 10, 10))
    expect(icon).to_have_css("background-image", re.compile("data:image/png"))
    editor.button("Remove image").click()
    expect(icon).to_have_css("background-image", 'url("data:,robot")')
    editor.menu.select_option(ANY)
    expect(icon).to_be_hidden()


def test_icon_that_arrives_later(open_editor):
    """The helper has to download it first. The menu may be open by then, so it's left alone."""
    editor = open_editor(only(slack(settings={"workspace": "T2"})), choices=choices(CLUB))
    expect(on_button(editor)).to_be_hidden()
    editor.click(SLACK_NAME)
    option = editor.menu.locator("option").nth(1).element_handle()
    later = choices(CLUB | {"icon": "data:,robot"})
    editor.mac(f"mac.state.choices = {json.dumps(later)}")
    expect(on_button(editor)).to_be_visible()
    assert option.evaluate("(option) => option.isConnected")


def test_slack_badge(open_editor):
    """With a workspace it's only the one from there, so it's another number."""
    layout = only(slack(), slack(name="slack-2", x=24, settings={"workspace": "T1"}))
    editor = open_editor(layout, choices=choices(CLUB, BAKERY))
    badges = editor.page.locator(".place .slack .badge")
    expect(badges).to_have_text(["5", "2"])
    click_at(editor, slack())
    editor.menu.select_option("Robot Club")
    expect(badges).to_have_text(["2", "2"])
    editor.menu.select_option(ANY)
    expect(badges).to_have_text(["5", "2"])


def test_workspace_from_the_keyboard(open_editor):
    editor = open_editor(only(slack()), choices=choices(CLUB, BAKERY))
    editor.place(SLACK_NAME).focus()
    editor.page.keyboard.press("Enter")
    expect(editor.menu).to_be_focused()
    editor.page.keyboard.type("Robot")
    assert editor.file == only(slack(settings={"workspace": "T2"}))
    expect(editor.menu).to_be_focused()
    others = [
        editor.button("Choose image…"),
        editor.button("Take off the screen"),
    ]
    for control in others:
        editor.page.keyboard.press("Tab")
        expect(control).to_be_focused()
    for _ in others:
        editor.page.keyboard.press("Shift+Tab")
    expect(editor.menu).to_be_focused()
    editor.page.keyboard.press("Escape")
    expect(editor.place(SLACK_NAME)).to_be_focused()


@pytest.mark.parametrize("offered", [{}, choices(), choices(CLUB)])
def test_workspace_that_isnt_offered(open_editor, offered):
    """Set by hand, or Slack's file can't be read. It's still what the button opens."""
    layout = only(slack(settings={"workspace": "T0123ABCD"}))
    editor = open_editor(layout, choices=offered)
    editor.click(SLACK_NAME)
    expect(editor.menu).to_have_value("T0123ABCD")
    assert editor.offered()[-1] == "T0123ABCD"
    assert editor.saves == []
    editor.menu.select_option(ANY)
    editor.run("undo")
    expect(editor.menu).to_have_value("T0123ABCD")
    assert editor.file == layout


def test_workspaces_that_change(open_editor):
    editor = open_editor(only(slack(settings={"workspace": "T1"})), choices=choices(CLUB))
    editor.click(SLACK_NAME)
    editor.menu.focus()
    assert editor.offered() == [ANY, "Robot Club", "T1"]
    editor.mac(f"mac.state.choices = {json.dumps(choices(CLUB, BAKERY))}")
    assert editor.offered() == [ANY, "Robot Club", "Night  Bakery"]
    expect(editor.menu).to_have_value("T1")
    expect(editor.menu).to_be_focused()
    assert editor.saves == []


def test_open_menu_is_left_alone(open_editor):
    """Nothing in it changed, so its options have to stay the same ones."""
    editor = open_editor(only(slack()), choices=choices(CLUB, BAKERY))
    editor.click(SLACK_NAME)
    option = editor.menu.locator("option").last.element_handle()
    editor.mac("mac.state.connected = false")
    editor.expect_status("Not connected")
    assert option.evaluate("(option) => option.isConnected")


def test_no_menu_while_the_file_has_a_mistake(open_editor):
    editor = open_editor(only(slack()), choices=choices(CLUB))
    editor.click(SLACK_NAME)
    editor.mac("mac.state.error = 'not valid JSON'")
    expect(editor.menu).to_be_disabled()
    editor.mac("delete mac.state.error")
    expect(editor.menu).to_be_enabled()


# --- Several of a kind --------------------------------------------------------------------------

# The second one took the place of the mic button. Each shows another badge, to tell them apart.
FIRST = {"type": "github", "x": 584, "y": 584, "w": 112, "h": 112, "settings": {"show_read": False}}
SECOND = FIRST | {"name": "github-2", "x": 164, "settings": {"show_unread": False}}
NO_GITHUB = without(DEFAULT_LAYOUT, MIC, GITHUB)


def with_githubs(*githubs: dict) -> dict:
    return NO_GITHUB | {"widgets": [*NO_GITHUB["widgets"], *githubs]}


TWO = with_githubs(FIRST, SECOND)


def click_at(editor: Editor, widget: dict) -> None:
    editor.page.mouse.click(*editor.point(widget["x"] + 30, widget["y"] + 30))


def drag_from(editor: Editor, widget: dict, x: float, y: float) -> None:
    """Drag whatever is where the widget is, until the pointer is at (x, y)."""
    editor.page.mouse.move(*editor.point(widget["x"] + 30, widget["y"] + 30))
    editor.page.mouse.down()
    editor.page.mouse.move(*editor.point(x, y), steps=5)


def selected_badges(editor: Editor) -> list[str]:
    return editor.page.locator(".place.selected .github .badge:visible").all_text_contents()


def test_two_of_a_kind(open_editor):
    """Opening them writes no names into the file."""
    editor = open_editor(TWO)
    expect(editor.place(GITHUB_NAME)).to_have_count(2)
    assert badges(editor) == ["2", "6"]  # one each
    expect(editor.row(GITHUB_NAME)).to_have_count(1)
    expect(editor.row(GITHUB_NAME).locator(".note")).to_have_text("2 on the screen")
    assert editor.on_screen == set(editor.shown())
    assert editor.saves == []


def test_each_copy_has_its_own_settings(open_editor):
    editor = open_editor(TWO)
    unread = editor.switch("Unread")
    click_at(editor, SECOND)
    assert selected_badges(editor) == ["6"]
    expect(unread).not_to_be_checked()
    unread.click()
    assert selected_badges(editor) == ["2", "6"]
    changed = SECOND | {"settings": {"show_unread": True}}
    assert editor.file == with_githubs(FIRST, changed)

    click_at(editor, FIRST)  # the panel is for this one now
    assert selected_badges(editor) == ["2"]
    editor.switch("Read, but not done").click()
    assert editor.file == with_githubs(FIRST | {"settings": {"show_read": True}}, changed)
    editor.run("undo")
    editor.run("undo")
    assert editor.file == TWO


def test_each_copy_moves_on_its_own(open_editor):
    editor = open_editor(TWO)
    drag_from(editor, SECOND, 330, 600)
    expect(editor.page.locator(".held")).to_have_count(1)
    editor.page.mouse.up()
    first, second = (w for w in editor.file["widgets"] if w["type"] == "github")
    assert first == FIRST  # still without a name
    assert second == SECOND | {"x": 304}
    click_at(editor, FIRST)
    editor.page.keyboard.press("ArrowLeft")
    first, second = (w for w in editor.file["widgets"] if w["type"] == "github")
    assert first["x"] < FIRST["x"]
    assert "name" not in first
    editor.run("undo")
    editor.run("undo")
    assert editor.file == TWO


@pytest.mark.parametrize(("gone", "stays"), [(FIRST, SECOND), (SECOND, FIRST)])
def test_each_copy_can_be_taken_off(open_editor, gone, stays):
    """In every way, and the other one stays."""

    def drag_it_off(editor: Editor) -> None:
        drag_from(editor, gone, 300, -60)
        expect(editor.row(GITHUB_NAME)).to_have_class("row on target")
        editor.page.mouse.up()

    def press_delete(editor: Editor) -> None:
        click_at(editor, gone)
        editor.page.keyboard.press("Delete")

    def press_the_button(editor: Editor) -> None:
        click_at(editor, gone)
        editor.settings.get_by_role("button", name="Take off the screen").click()

    editor = open_editor(TWO)
    for take_off in (drag_it_off, press_delete, press_the_button):
        take_off(editor)
        assert editor.file == with_githubs(stays)
        expect(editor.row(GITHUB_NAME).locator(".note")).to_have_text("On the screen")
        editor.run("undo")
        assert editor.file == TWO


def test_delete_in_a_row_of_several(open_editor):
    """It takes off the selected one, or else the first."""
    editor = open_editor(TWO)
    row = editor.row(GITHUB_NAME)
    click_at(editor, SECOND)
    row.focus()
    editor.page.keyboard.press("Delete")
    assert editor.file == with_githubs(FIRST)
    expect(row).to_be_focused()
    editor.run("undo")
    editor.page.mouse.click(*editor.point(150, 400))  # between two widgets
    row.focus()
    editor.page.keyboard.press("Delete")
    assert editor.file == with_githubs(SECOND)


def test_reset_with_several_of_a_kind(open_editor):
    """The one with the name from the default layout stays, with its settings."""
    editor = open_editor(TWO)
    editor.run("reset")
    assert editor.file == with_settings(show_read=False)
    editor.run("undo")
    assert editor.file == TWO


def test_name_that_moves_to_another_kind(open_editor):
    """In a file that's edited by hand. The old widget isn't in the way of the new one."""
    clock = {"type": "clock", "name": "mine", "x": 24, "y": 24, "w": 252, "h": 182}
    editor = open_editor({"widgets": [clock]})
    editor.mac(f"mac.state.layout = {json.dumps({'widgets': [FIRST | {'name': 'mine'}]})}")
    assert editor.shown() == {GITHUB_NAME: [584, 584]}
    assert badges(editor) == ["2"]


def test_named_after_its_kind_in_the_file(open_editor):
    """That's the name it has anyway, so it's the same one as in the default layout."""
    widgets = [w | {"name": "macro-mic"} if w.get("id") == "mic" else w for w in SWAPPED["widgets"]]
    editor = open_editor({"widgets": widgets})
    editor.click(MIC_NAME)
    editor.run("reset")
    assert editor.shown()[MIC_NAME] == [164, 584]
    expect(editor.page.locator(".place.selected")).to_have_count(1)
    mic = next(w for w in editor.file["widgets"] if w.get("id") == "mic")
    assert mic["name"] == "macro-mic"


# --- Another one from the library ----------------------------------------------------------------


def github(x: int, y: int, **fields) -> dict:
    return {"type": "github", "x": x, "y": y, "w": 112, "h": 112} | fields


def lock(x: int, y: int, **fields) -> dict:
    return {"type": "macro", "id": "lock", "x": x, "y": y, "w": 112, "h": 112} | fields


def press_enter(editor: Editor, name: str) -> None:
    editor.row(name).focus()
    editor.page.keyboard.press("Enter")


def names(editor: Editor) -> list[str | None]:
    """The names in the file. None for a widget without one."""
    return [widget.get("name") for widget in editor.file["widgets"]]


def test_drag_out_another_one(open_editor):
    """It starts with the default settings, and the first one stays as it is."""
    editor = open_editor(with_githubs(FIRST))
    editor.drag_row(GITHUB_NAME, 220, 640)
    expect(editor.page.locator("#slot")).to_have_class("slot on")
    expect(editor.row(GITHUB_NAME).locator(".note")).to_have_text("2 on the screen")
    expect(editor.place(GITHUB_NAME)).to_have_count(2)
    assert editor.saves == []
    editor.page.mouse.up()
    assert editor.file == with_githubs(FIRST, github(164, 584, name="github-2"))
    assert badges(editor) == ["2", "2", "6"]
    expect(editor.row(GITHUB_NAME).locator(".note")).to_have_text("2 on the screen")
    editor.run("undo")
    assert editor.file == with_githubs(FIRST)
    expect(editor.row(GITHUB_NAME).locator(".note")).to_have_text("On the screen")


def test_enter_adds_another_one(open_editor):
    editor = open_editor(with_githubs(FIRST))
    press_enter(editor, GITHUB_NAME)
    assert editor.file == with_githubs(FIRST, github(164, 584, name="github-2"))
    expect(editor.page.locator(".place:focus")).to_have_attribute("aria-label", re.compile("row 9"))
    expect(editor.page.locator("#spoken")).to_have_text(f"{GITHUB_NAME}: column 3, row 9")
    expect(editor.row(GITHUB_NAME)).to_have_accessible_name(
        "GitHub: 2 on the screen. Enter adds another one, Delete takes one off the screen."
    )
    editor.page.keyboard.press("ArrowRight")  # moves the new one
    assert editor.file["widgets"][-2:] == [FIRST, github(304, 584, name="github-2")]
    editor.page.keyboard.press("Enter")  # on to its settings
    editor.switch("Read, but not done").click()
    assert editor.file["widgets"][-1]["settings"] == {"show_read": False}
    for _ in range(3):
        editor.run("undo")
    assert editor.file == with_githubs(FIRST)


def test_adding_more_until_its_full(open_editor):
    editor = open_editor({"widgets": []})
    for _ in range(25):
        press_enter(editor, LOCK_NAME)
    assert names(editor) == [None, *(f"macro-lock-{number}" for number in range(2, 26))]
    expect(editor.row(LOCK_NAME).locator(".note")).to_have_text("25 on the screen")
    press_enter(editor, LOCK_NAME)
    expect(editor.message).to_contain_text("no room for it")
    assert len(editor.saves) == 25


def test_every_widget_can_be_there_twice(open_editor):
    editor = open_editor({"widgets": []})
    for name in editor.rows():
        editor.mac("mac.state.layout = { widgets: [] }")
        press_enter(editor, name)
        press_enter(editor, name)
        first, second = editor.file["widgets"]
        assert "name" not in first
        kind = "-".join(first[key] for key in ("type", "id") if key in first)
        assert second["name"] == f"{kind}-2"


def test_free_names(open_editor):
    """Free among all widgets, and the first one that is. Gaps are filled again."""
    others = [
        github(24, 24, name="macro-lock"),
        github(164, 24, name="macro-lock-3"),
        github(304, 24, name="github-2"),
    ]
    editor = open_editor({"widgets": others})
    for name in (LOCK_NAME, LOCK_NAME, GITHUB_NAME, GITHUB_NAME):
        press_enter(editor, name)
    new = names(editor)[3:]
    assert new == ["macro-lock-2", "macro-lock-4", None, "github-3"]


def test_the_first_name_is_free_again(open_editor):
    """With only github-2 on the screen, a new one needs no name."""
    editor = open_editor(with_githubs(SECOND))
    press_enter(editor, GITHUB_NAME)
    assert names(editor)[-2:] == ["github-2", None]


def test_copy_that_didnt_make_it(open_editor):
    """It leaves nothing behind, and its name is still free."""
    editor = open_editor(with_githubs(FIRST))
    before = editor.shown()

    def nothing_happened() -> None:
        expect(editor.place(GITHUB_NAME)).to_have_count(1)
        expect(editor.row(GITHUB_NAME).locator(".note")).to_have_text("On the screen")
        assert "undo" not in editor.commands
        assert editor.shown() == before
        assert editor.saves == []

    editor.drag_row(GITHUB_NAME, 220, 640)
    expect(editor.place(GITHUB_NAME)).to_have_count(2)
    editor.page.mouse.move(100, 400, steps=5)  # back into the library
    expect(editor.row(GITHUB_NAME)).to_have_class("row on away")  # not a target: it isn't taken off
    editor.page.mouse.up()
    nothing_happened()

    editor.drag_row(GITHUB_NAME, 220, 640)
    editor.page.keyboard.press("Escape")
    editor.page.mouse.up()
    nothing_happened()

    editor.drag_row("Player", 80, 300)  # two of those don't fit
    expect(editor.message).to_contain_text("no room for it here")
    editor.page.mouse.up()
    nothing_happened()

    editor.drag_row(GITHUB_NAME, 220, 640)
    editor.page.mouse.up()
    assert names(editor)[-1] == "github-2"


def test_copy_takes_the_place_of_another_kind(open_editor):
    """The default layout is full."""
    editor = open_editor()
    before = editor.on_screen
    editor.drag_row(GITHUB_NAME, 230, 650)
    editor.page.mouse.up()
    assert editor.file["widgets"] == [
        github(164, 584, name="github-2") if widget.get("id") == "mic" else widget
        for widget in DEFAULT_LAYOUT["widgets"]
    ]
    assert editor.on_screen == before - {MIC_NAME}
    editor.run("undo")
    assert editor.file == DEFAULT_LAYOUT


def test_copy_takes_the_place_of_the_one_with_the_name(open_editor):
    """Then the name is free, so the new one doesn't need another one."""
    editor = open_editor(with_settings(show_read=False))
    editor.drag_row(GITHUB_NAME, 640, 640)
    expect(editor.row(GITHUB_NAME).locator(".note")).to_have_text("On the screen")
    editor.page.mouse.up()
    assert editor.file == DEFAULT_LAYOUT
    assert editor.shown()[GITHUB_NAME] == [584, 584]
    assert badges(editor) == ["2", "6"]
    editor.run("undo")
    assert editor.file == with_settings(show_read=False)

    mine = [lock(584, 584) | {"name": "github"} if w["type"] == "github" else w
            for w in DEFAULT_LAYOUT["widgets"]]  # fmt: skip
    editor.mac(f"mac.state.layout = {json.dumps({'widgets': mine})}")
    editor.drag_row(GITHUB_NAME, 640, 640)
    editor.page.mouse.up()
    assert editor.file["widgets"] == DEFAULT_LAYOUT["widgets"]


# --- Undo and Reset -----------------------------------------------------------------------------


def test_undo(open_editor):
    editor = open_editor()
    editor.drop(MIC_NAME, 590, 570)
    editor.drop("Player", 164, 24)
    first, second = editor.saves
    assert first != second
    editor.run("undo")
    assert editor.file == first
    editor.run("undo")
    assert editor.file == DEFAULT_LAYOUT
    editor.run("undo")  # nothing left
    assert len(editor.saves) == 4


def test_undo_waits_for_the_end_of_a_drag(open_editor):
    editor = open_editor()
    editor.drop(MIC_NAME, 590, 570)
    editor.drag("Player", 164, 24)
    editor.run("undo")
    editor.page.mouse.up()
    assert len(editor.saves) == 2
    assert editor.saves[1] != DEFAULT_LAYOUT


def test_hidden_widget_stays_hidden_until_reset(open_editor):
    layout = without(DEFAULT_LAYOUT, ("clock", None))
    editor = open_editor(layout)
    assert "Clock" not in editor.shown()
    editor.drop(MIC_NAME, 590, 570)
    assert len(editor.file["widgets"]) == len(layout["widgets"])
    editor.run("reset")
    assert editor.file == DEFAULT_LAYOUT
    assert editor.shown()["Clock"] == [164, 24]
    assert "reset" not in editor.commands


def test_rotate(open_editor):
    editor = open_editor()
    before = editor.shown()
    for _ in range(4):
        editor.run("rotateClockwise")
    assert editor.saves == [DEFAULT_LAYOUT | {"rotation": r} for r in (90, 180, 270, 0)]
    expect(editor.message).to_have_text("Not turned anymore. The sidebox restarts to show it.")
    editor.run("undo")
    assert editor.file["rotation"] == 270
    editor.run("rotateCounterclockwise")
    assert editor.file["rotation"] == 180
    editor.run("rotateCounterclockwise")
    expect(editor.message).to_have_text("Turned by 90°. The sidebox restarts to show it.")
    editor.run("rotateCounterclockwise")
    editor.run("rotateCounterclockwise")
    assert editor.file["rotation"] == 270
    assert editor.shown() == before  # here, everything stays upright


def test_reset_and_moving_keep_the_rotation(open_editor):
    editor = open_editor(DEFAULT_LAYOUT | {"rotation": 90})
    assert "reset" not in editor.commands
    editor.drop(MIC_NAME, 590, 570)
    assert editor.file == SWAPPED | {"rotation": 90}
    editor.run("reset")
    assert editor.file == DEFAULT_LAYOUT | {"rotation": 90}


# --- What's in the file -------------------------------------------------------------------------

BY_HAND = {
    "comment": "mine",
    "widgets": [
        {"type": "clock", "x": 5, "y": 7, "w": 252, "h": 182, "face": "round", "seconds": True},
        {"type": "made-up", "x": 300, "y": 11, "w": 300, "h": 100, "city": "<b>Delft</b>"},
        {"type": "macro", "id": "coffee", "x": 31, "y": 333, "w": 112, "h": 112, "cups": None},
        {"type": "constructor", "x": 600, "y": 600, "w": 50, "h": 50},
        {"type": "github", "x": 401, "y": 402, "w": 112, "h": 112, "settings": {"new": [1]}},
    ],
}


def test_layout_off_the_grid_is_shown_as_it_is(open_editor):
    editor = open_editor(BY_HAND)
    assert list(editor.shown().values()) == [[w["x"], w["y"]] for w in BY_HAND["widgets"]]
    editor.press("Clock")  # only a click
    editor.page.mouse.up()
    editor.page.wait_for_timeout(SETTLE_MS)
    assert editor.saves == []


def test_moving_puts_everything_on_the_grid_and_loses_nothing(open_editor):
    editor = open_editor(BY_HAND)
    editor.drop("Clock", 24, 500)
    file = editor.file
    assert all((w["x"] - 24) % 70 == 0 and (w["y"] - 24) % 70 == 0 for w in file["widgets"])

    def without_positions(layout: dict) -> dict:
        return layout | {"widgets": [w | {"x": 0, "y": 0} for w in layout["widgets"]]}

    assert without_positions(file) == without_positions(BY_HAND)
    editor.run("undo")
    assert editor.file == BY_HAND


def test_unknown_widgets_are_boxes_with_their_name(open_editor):
    editor = open_editor(BY_HAND)
    names = ["made-up", "macro coffee", "constructor"]
    assert editor.page.locator(".unknown").all_text_contents() == names


def test_reset_keeps_fields_it_doesnt_know(open_editor):
    editor = open_editor(BY_HAND)
    editor.run("reset")
    file = editor.file
    assert file["comment"] == "mine"
    github = next(w for w in with_settings(new=[1])["widgets"] if w["type"] == "github")
    assert github in file["widgets"]


# --- Saving that fails --------------------------------------------------------------------------


def test_failed_save_is_visible_and_loses_nothing(open_editor):
    editor = open_editor()
    editor.page.evaluate("mac.fail = 'the disk is full'")
    editor.drop(MIC_NAME, 590, 570)
    expect(editor.message).to_contain_text("the disk is full")
    editor.expect_status("Not saved")
    assert editor.shown()[MIC_NAME] == [584, 584]

    # Plugging it out and in has nothing to do with the file, so the change has to survive that
    editor.mac("mac.state.connected = false")
    editor.mac("mac.state.connected = true")
    assert editor.shown()[MIC_NAME] == [584, 584]
    expect(editor.message).to_contain_text("the disk is full")

    editor.page.evaluate("mac.fail = null")
    editor.page.get_by_role("button", name="Try again").click()
    assert editor.file == SWAPPED
    editor.expect_status("Connected")
    expect(editor.page.locator("#retry")).to_be_hidden()


def test_next_move_after_a_failed_save_saves_both(open_editor):
    editor = open_editor()
    editor.page.evaluate("mac.fail = 'the disk is full'")
    editor.drop(MIC_NAME, 590, 570)
    editor.expect_status("Not saved")
    editor.page.evaluate("mac.fail = null")
    editor.drop("Player", 164, 24)
    file = editor.file
    assert [(w["x"], w["y"]) for w in file["widgets"] if w.get("id") == "mic"] == [(584, 584)]
    assert [(w["x"], w["y"]) for w in file["widgets"] if w["type"] == "player"] == [(164, 24)]
    editor.expect_status("Connected")


def test_moving_on_while_a_save_takes_long(open_editor):
    editor = open_editor()
    editor.page.evaluate("void (mac.hold = new Promise((done) => { mac.release = done; }))")
    editor.drop(MIC_NAME, 590, 570)
    editor.drop("Player", 164, 24)
    editor.mac("")  # answers may not be older than what's on the page
    assert editor.shown()["Player"] == [164, 24]
    editor.page.evaluate("mac.release()")
    assert editor.shown()["Player"] == [164, 24]
    assert editor.file["widgets"] == editor.saves[-1]["widgets"]
    assert [(w["x"], w["y"]) for w in editor.file["widgets"] if w["type"] == "player"] == [
        (164, 24)
    ]
    assert "undo" in editor.commands


# --- Changes from outside -----------------------------------------------------------------------


def test_connection(open_editor):
    editor = open_editor(connected=False)
    editor.expect_status("Not connected")
    editor.drop(MIC_NAME, 590, 570)
    assert editor.saves == [SWAPPED]
    editor.mac("mac.state.connected = true")
    editor.expect_status("Connected")
    assert "undo" in editor.commands


def test_file_edited_by_hand(open_editor):
    editor = open_editor()
    editor.drop(MIC_NAME, 590, 570)
    editor.mac(f"mac.state.layout = {json.dumps(BY_HAND)}")
    assert editor.shown()["Clock"] == [5, 7]
    editor.run("undo")  # would throw away what was done by hand
    assert editor.file == BY_HAND


def test_file_edited_during_a_drag(open_editor):
    editor = open_editor()
    editor.drag("Clock", 300, 300)
    editor.mac("")  # nothing changed: the drag goes on
    expect(editor.page.locator(".held")).to_have_count(1)
    editor.mac(f"mac.state.layout = {json.dumps(BY_HAND)}")
    expect(editor.page.locator(".held")).to_have_count(0)
    editor.page.mouse.up()
    assert editor.shown()["Clock"] == [5, 7]
    assert editor.saves == []


def test_file_edited_while_something_isnt_saved(open_editor):
    editor = open_editor()
    editor.page.evaluate("mac.fail = 'the disk is full'")
    editor.drop(MIC_NAME, 590, 570)
    editor.expect_status("Not saved")
    editor.mac(f"mac.fail = null; mac.state.layout = {json.dumps(BY_HAND)}")
    assert editor.shown()["Clock"] == [5, 7]
    editor.run("undo")  # what I did is still there
    assert editor.file == SWAPPED


def test_mistake_in_the_file(open_editor):
    """Moving something would overwrite what's being edited by hand, so only Reset does that."""
    editor = open_editor()
    before = editor.shown()
    editor.mac("mac.state.error = 'clock and mute overlap'")
    expect(editor.message).to_contain_text("clock and mute overlap")
    editor.drop(MIC_NAME, 590, 570)
    editor.place(MIC_NAME).focus()
    editor.page.keyboard.press("ArrowRight")
    assert editor.commands == ["reset"]
    for command in ("rotateCounterclockwise", "rotateClockwise"):
        editor.run(command)  # clicked just before the mistake was found
    assert editor.shown() == before
    assert editor.saves == []
    editor.mac(f"delete mac.state.error; mac.state.layout = {json.dumps(SWAPPED)}")
    assert editor.shown()[MIC_NAME] == [584, 584]
    expect(editor.message).not_to_contain_text("overlap")


def test_mistake_in_the_file_that_was_taken_back(open_editor):
    editor = open_editor()
    editor.drop(MIC_NAME, 590, 570)
    editor.mac("mac.state.error = 'not valid JSON'")
    assert "undo" not in editor.commands
    editor.mac("delete mac.state.error")
    editor.run("undo")
    assert editor.file == DEFAULT_LAYOUT


def test_mistake_in_the_file_right_from_the_start(open_editor):
    editor = open_editor(error="not valid JSON", layout=None)
    assert editor.shown() == {}
    expect(editor.message).to_contain_text("not valid JSON")
    editor.run("reset")
    assert editor.file == DEFAULT_LAYOUT
    editor.expect_status("Connected")
    expect(editor.message).not_to_contain_text("not valid JSON")


# --- An image of one's own on a Slack button ----------------------------------------------------


def picture(editor: Editor, width: int, height: int) -> bytes:
    """A PNG of one color."""
    url = editor.page.evaluate(f"""() => {{
      const canvas = document.createElement('canvas');
      Object.assign(canvas, {{ width: {width}, height: {height} }});
      const context = canvas.getContext('2d');
      context.fillStyle = 'red';
      context.fillRect(0, 0, {width}, {height});
      return canvas.toDataURL();
    }}""")
    return base64.b64decode(url.split(",")[1])


def choose(editor: Editor, label: str, content: bytes, type: str = "image/png") -> None:
    with editor.page.expect_file_chooser() as chooser:
        editor.button(label).click()
    chooser.value.set_files({"name": "mine", "mimeType": type, "buffer": content})


def on_button(editor: Editor):
    return editor.page.locator(".place .slack .workspace-icon")


def size_of_saved(editor: Editor, name: str) -> tuple[int, int]:
    """From the PNG's header."""
    png = base64.b64decode(editor.page.evaluate(f"mac.images['{name}']"))
    return struct.unpack(">II", png[16:24])


def test_choose_an_image(open_editor):
    editor = open_editor(only(slack(settings={"workspace": "T2"})), choices=choices(CLUB))
    editor.click(SLACK_NAME)
    expect(on_button(editor)).to_be_hidden()
    expect(editor.button("Remove image")).to_be_hidden()
    choose(editor, "Choose image…", picture(editor, 1000, 500))
    expect(on_button(editor)).to_be_visible()
    assert editor.file == only(slack(settings={"workspace": "T2", "image": "1.png"}))
    assert size_of_saved(editor, "1.png") == (256, 128)
    choose(editor, "Change image…", picture(editor, 40, 30))
    expect(on_button(editor)).to_have_css("background-image", re.compile("data:image/png"))
    assert editor.file == only(slack(settings={"workspace": "T2", "image": "2.png"}))
    assert size_of_saved(editor, "2.png") == (256, 192)
    editor.run("undo")
    assert editor.file == only(slack(settings={"workspace": "T2", "image": "1.png"}))
    editor.button("Remove image").click()
    expect(on_button(editor)).to_be_hidden()
    expect(editor.button("Choose image…")).to_be_focused()
    assert editor.file == only(slack(settings={"workspace": "T2"}))


def test_image_from_before(open_editor):
    """One that's in the layout already, and one that the Mac doesn't have."""
    there = slack(settings={"image": "cat.png"})
    missing = slack(name="slack-2", x=24, settings={"image": "dog.png"})
    editor = open_editor(only())
    editor.mac(f"""
        mac.images['cat.png'] = '{base64.b64encode(picture(editor, 10, 10)).decode()}';
        mac.state.layout = {json.dumps(only(there, missing))}""")
    expect(on_button(editor).nth(0)).to_be_visible()
    expect(on_button(editor).nth(1)).to_be_hidden()
    click_at(editor, missing)
    editor.button("Remove image").click()
    assert editor.file == only(there, missing | {"settings": {}})


def test_not_an_image(open_editor):
    editor = open_editor(only(slack()))
    editor.click(SLACK_NAME)
    choose(editor, "Choose image…", b"Not an image")
    expect(editor.settings).to_contain_text("an image that can be shown")
    assert editor.saves == []
    choose(editor, "Choose image…", picture(editor, 10, 10))
    expect(on_button(editor)).to_be_visible()
    expect(editor.settings).not_to_contain_text("an image that can be shown")


def test_image_that_cannot_be_saved(open_editor):
    editor = open_editor(only(slack()))
    editor.click(SLACK_NAME)
    editor.page.evaluate("mac.fail = 'The disk is full'")
    choose(editor, "Choose image…", picture(editor, 10, 10))
    expect(editor.settings).to_contain_text("The disk is full")
    expect(editor.button("Choose image…")).to_be_visible()
    assert editor.saves == []


def test_image_goes_to_the_button_it_was_chosen_for(open_editor):
    """Also if another one was clicked before it was saved."""
    first, second = slack(), slack(name="slack-2", x=24)
    editor = open_editor(only(first, second))
    click_at(editor, first)
    editor.mac("mac.hold = new Promise((done) => { mac.release = done; })")
    choose(editor, "Choose image…", picture(editor, 10, 10))
    click_at(editor, second)
    expect(on_button(editor).nth(0)).to_be_hidden()
    editor.page.evaluate("mac.release()")
    expect(on_button(editor).nth(0)).to_be_visible()
    assert editor.file == only(first | {"settings": {"image": "1.png"}}, second)
