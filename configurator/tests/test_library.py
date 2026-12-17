"""The sidebar with all the widgets: putting them on the screen, also another one of a kind."""

import json
import re

import pytest
from editor import (
    BY_HAND,
    FIRST,
    GITHUB,
    GITHUB_NAME,
    LOCK_NAME,
    MIC,
    MIC_NAME,
    SECOND,
    SMALLEST,
    Editor,
    badges,
    with_githubs,
    with_settings,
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
