"""The sidebar with the settings of the widget that was clicked.

The controls that are more than a switch have their own files: test_menu.py and
test_image_picker.py. What a widget shows with its settings is in test_widget_settings.py.
"""

import json

from editor import GITHUB, GITHUB_NAME, LOCK_NAME, MIC_NAME, badges, with_settings, without
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect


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
