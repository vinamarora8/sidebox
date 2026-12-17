"""The sidebar with all the widgets: what it shows, and putting them on the screen and taking them
off. Adding another one of a kind is in test_copies.py."""

import json

import pytest
from editor import (
    BY_HAND,
    GITHUB,
    GITHUB_NAME,
    LOCK_NAME,
    MIC,
    MIC_NAME,
    SMALLEST,
    without,
)
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect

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


@pytest.mark.parametrize("key", ["Delete", "Backspace"])
def test_delete_an_unknown_widget(open_editor, key):
    editor = open_editor(BY_HAND)
    editor.click("made-up")
    expect(editor.settings).to_contain_text("no settings")
    expect(editor.message).to_contain_text("Press Delete")
    assert "Delete takes it off" in editor.place("made-up").get_attribute("aria-label")
    editor.page.keyboard.press(key)
    assert editor.file == without(BY_HAND, ("made-up", None))
    expect(editor.page.locator("#spoken")).to_have_text("made-up: taken off the screen")
    editor.run("undo")
    assert editor.file == BY_HAND


def test_drag_an_unknown_widget_off_the_screen(open_editor):
    editor = open_editor(BY_HAND)
    editor.drag_to_library("made-up")
    expect(editor.message).to_contain_text("Let go to take it off")
    expect(editor.page.locator("#library")).to_have_class("library")
    editor.page.mouse.up()
    assert editor.file == without(BY_HAND, ("made-up", None))
    assert "made-up" not in editor.shown()
    editor.run("undo")
    assert editor.file == BY_HAND


def test_replace_an_unknown_widget_on_a_full_screen(open_editor):
    layout = {
        "widgets": [
            w | {"id": "coffee", "settings": {"cups": 2}} if w.get("id") == "mic" else w
            for w in DEFAULT_LAYOUT["widgets"]
        ]
    }
    editor = open_editor(layout)
    editor.drag_row(MIC_NAME, 230, 650)
    editor.page.mouse.up()
    assert editor.file == DEFAULT_LAYOUT
    editor.run("undo")
    assert editor.file == layout
