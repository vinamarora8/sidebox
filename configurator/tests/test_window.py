"""Opening the editor, and how it fits into the app's window: sidebars, title bar, colors."""

import re

import pytest
from editor import CLAUDE_NAME, LOCK_NAME, SETTLE_MS, SMALLEST
from fake_mac import PAGE
from playwright.sync_api import Page, expect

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
    editor = open_editor()
    editor.page.emulate_media(color_scheme=scheme)
    editor.click(CLAUDE_NAME)
    switch = editor.switch("Show usage consumed")
    switch.click()  # it has the accent color while it's on
    names = ["window", "sidebar", "accent", "separator"]
    editor.look(
        colors={name: f"light-dark(rgb(255 {i} 0), rgb(100 {i} 0))" for i, name in enumerate(names)}
    )
    expect(editor.page.locator("body")).to_have_css("background-color", f"rgb({red}, 0, 0)")
    for sidebar in (".library", ".settings"):
        expect(editor.page.locator(sidebar)).to_have_css("background-color", f"rgb({red}, 1, 0)")
    expect(switch).to_have_css("background-color", f"rgb({red}, 2, 0)")
    assert f"rgb({red}, 3, 0)" in editor.style(".settings", "boxShadow")


def test_window_behind_another_one(open_editor):
    """The sidebars are dimmed until it's in front again."""
    editor = open_editor()
    editor.click(CLAUDE_NAME)
    editor.switch("Show usage consumed").click()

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
