"""Several widgets of a kind on the screen, which are told apart by their names: how they're kept
apart, and adding another one from the library."""

import json
import re

import pytest
from editor import (
    GITHUB,
    GITHUB_NAME,
    LOCK_NAME,
    MIC,
    MIC_NAME,
    SWAPPED,
    Editor,
    badges,
    click_at,
    with_settings,
    without,
)
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect

# The second one took the place of the mic button. Each shows another number, to tell them apart.
PLACE = {"type": "github", "x": 584, "y": 584, "w": 112, "h": 112}
FIRST = PLACE | {"settings": {"bottom_shows": "unread"}}
SECOND = PLACE | {"name": "github-2", "x": 164, "settings": {"top_shows": "read"}}
NO_GITHUB = without(DEFAULT_LAYOUT, MIC, GITHUB)


def with_githubs(*githubs: dict) -> dict:
    return NO_GITHUB | {"widgets": [*NO_GITHUB["widgets"], *githubs]}


TWO = with_githubs(FIRST, SECOND)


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
    assert badges(editor) == ["2", "2", "6", "6"]  # two each
    expect(editor.row(GITHUB_NAME)).to_have_count(1)
    expect(editor.row(GITHUB_NAME).locator(".note")).to_have_text("2 on the screen")
    assert editor.on_screen == set(editor.shown())
    assert editor.saves == []


def test_each_copy_has_its_own_settings(open_editor):
    editor = open_editor(TWO)
    top = editor.settings.get_by_role("combobox").first
    blue = editor.color("Top right", "Blue")
    click_at(editor, SECOND)
    assert selected_badges(editor) == ["6", "6"]
    expect(top).to_have_value("read")
    top.select_option("Unread")
    blue.click()
    assert selected_badges(editor) == ["2", "6"]
    changed = SECOND | {"settings": {"top_color": "blue"}}
    assert editor.file == with_githubs(FIRST, changed)

    click_at(editor, FIRST)  # the panel is for this one now
    assert selected_badges(editor) == ["2", "2"]
    expect(blue).not_to_be_checked()
    editor.color("Bottom right", "Green").click()
    changed_first = FIRST | {"settings": {"bottom_shows": "unread", "bottom_color": "green"}}
    assert editor.file == with_githubs(changed_first, changed)
    editor.run("undo")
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

    editor = open_editor(TWO)
    for take_off in (drag_it_off, press_delete):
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
    assert editor.file == with_settings(bottom_shows="unread")
    editor.run("undo")
    assert editor.file == TWO


def test_name_that_moves_to_another_kind(open_editor):
    """In a file that's edited by hand. The old widget isn't in the way of the new one."""
    clock = {"type": "clock", "name": "mine", "x": 24, "y": 24, "w": 252, "h": 182}
    editor = open_editor({"widgets": [clock]})
    editor.mac(f"mac.state.layout = {json.dumps({'widgets': [FIRST | {'name': 'mine'}]})}")
    assert editor.shown() == {GITHUB_NAME: [584, 584]}
    assert badges(editor) == ["2", "2"]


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
    assert badges(editor) == ["2", "2", "2", "6"]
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
    editor.color("Top right", "Blue").click()
    assert editor.file["widgets"][-1]["settings"] == {"top_color": "blue"}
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
    editor = open_editor(with_settings(bottom_shows="unread"))
    editor.drag_row(GITHUB_NAME, 640, 640)
    expect(editor.row(GITHUB_NAME).locator(".note")).to_have_text("On the screen")
    editor.page.mouse.up()
    assert editor.file == DEFAULT_LAYOUT
    assert editor.shown()[GITHUB_NAME] == [584, 584]
    assert badges(editor) == ["2", "6"]
    editor.run("undo")
    assert editor.file == with_settings(bottom_shows="unread")

    mine = [lock(584, 584) | {"name": "github"} if w["type"] == "github" else w
            for w in DEFAULT_LAYOUT["widgets"]]  # fmt: skip
    editor.mac(f"mac.state.layout = {json.dumps({'widgets': mine})}")
    editor.drag_row(GITHUB_NAME, 640, 640)
    editor.page.mouse.up()
    assert editor.file["widgets"] == DEFAULT_LAYOUT["widgets"]
