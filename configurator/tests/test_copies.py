"""Several widgets of a kind on the screen, which are told apart by their names."""

import json

import pytest
from editor import (
    FIRST,
    GITHUB_NAME,
    MIC_NAME,
    SECOND,
    SWAPPED,
    Editor,
    badges,
    click_at,
    with_githubs,
    with_settings,
)
from playwright.sync_api import expect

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
