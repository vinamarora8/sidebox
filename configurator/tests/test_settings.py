"""The sidebar with the settings of the widget that was clicked.

The controls that are more than a switch have their own files: test_menu.py, test_colors.py and
test_image_picker.py. What a widget shows with its settings is in its own widgets/*/test_editor.py.
"""

import json

from editor import (
    CLAUDE_NAME,
    GITHUB,
    GITHUB_NAME,
    LOCK_NAME,
    MIC_NAME,
    badges,
    with_settings,
    without,
)
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect


def top_menu(editor):
    """What the GitHub button's top badge shows: the first one of its settings."""
    return editor.settings.get_by_role("combobox").first


def test_settings_from_the_file(open_editor):
    editor = open_editor(with_settings(top_shows="read"))
    assert badges(editor) == ["6", "6"]
    editor.click(GITHUB_NAME)
    expect(top_menu(editor)).to_have_value("read")
    other = with_settings(bottom_shows="unread")
    editor.mac(f"mac.state.layout = {json.dumps(other)}")
    expect(top_menu(editor)).to_have_value("unread")
    assert badges(editor) == ["2", "2"]
    assert editor.saves == []


def test_moving_and_reset_keep_the_settings(open_editor):
    editor = open_editor(with_settings(bottom_shows="unread"))
    editor.drop(GITHUB_NAME, 164, 570)
    assert badges(editor) == ["2", "2"]
    editor.run("reset")
    assert editor.file == with_settings(bottom_shows="unread")


def test_which_widget_the_panel_is_for(open_editor):
    editor = open_editor()
    expect(editor.settings).to_have_text("Click a widget to see its settings.")
    editor.click("Clock")
    expect(editor.settings).to_contain_text("Clock")
    expect(editor.settings).to_contain_text("This widget has no settings.")
    editor.click(GITHUB_NAME)
    editor.drop(MIC_NAME, 304, 570)  # a drag doesn't select
    expect(editor.settings).to_contain_text(GITHUB_NAME)
    expect(editor.page.locator(".selected")).to_have_count(1)
    editor.page.mouse.click(*editor.point(150, 400))  # between two widgets
    expect(editor.settings).to_have_text("Click a widget to see its settings.")
    expect(editor.page.locator(".selected")).to_have_count(0)


def test_delete_works_for_the_selected_widget(open_editor):
    """Wherever the focus is, since the message under the screen says so."""
    editor = open_editor(with_settings(bottom_shows="unread"))
    editor.click(GITHUB_NAME)
    expect(editor.message).to_contain_text("Press Delete")
    top_menu(editor).focus()
    editor.page.keyboard.press("Backspace")
    assert editor.file == without(DEFAULT_LAYOUT, GITHUB)
    expect(editor.settings).to_have_text("Click a widget to see its settings.")
    editor.run("undo")
    assert editor.file == with_settings(bottom_shows="unread")  # with what was set
    expect(editor.row(GITHUB_NAME)).to_be_focused()
    editor.page.keyboard.press("Delete")
    assert GITHUB_NAME not in editor.shown()
    editor.page.keyboard.press("Delete")  # it's gone already
    assert len(editor.saves) == 3


def test_settings_from_the_keyboard(open_editor):
    editor = open_editor()
    used = editor.switch("Show usage consumed")
    editor.place(CLAUDE_NAME).focus()
    editor.page.keyboard.press("Enter")
    expect(used).to_be_focused()
    expect(used).not_to_be_checked()
    editor.page.keyboard.press("Space")
    expect(used).to_be_checked()
    claude = next(w for w in editor.file["widgets"] if w["type"] == "claude")
    assert claude["settings"] == {"show_used": True}
    expect(used).to_be_focused()
    editor.run("undo")
    assert editor.file == DEFAULT_LAYOUT
    editor.page.keyboard.press("Escape")
    expect(editor.place(CLAUDE_NAME)).to_be_focused()


def test_no_settings_while_the_file_has_a_mistake(open_editor):
    editor = open_editor()
    editor.click(GITHUB_NAME)
    editor.mac("mac.state.error = 'not valid JSON'")
    expect(top_menu(editor)).to_be_disabled()
    expect(editor.color("Top right", "Red")).to_be_disabled()
    editor.page.keyboard.press("Delete")
    assert editor.saves == []
    editor.mac("delete mac.state.error")
    expect(top_menu(editor)).to_be_enabled()
    expect(editor.color("Top right", "Red")).to_be_enabled()


def test_settings_are_gone_once_its_off_the_screen(open_editor):
    editor = open_editor(with_settings(bottom_shows="unread"))
    editor.click(GITHUB_NAME)
    editor.drag_to_library(GITHUB_NAME)
    editor.page.mouse.up()
    expect(editor.settings).to_have_text("Click a widget to see its settings.")
    editor.run("undo")
    assert editor.file == with_settings(bottom_shows="unread")
    expect(editor.settings.get_by_role("combobox").last).to_have_value("unread")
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
