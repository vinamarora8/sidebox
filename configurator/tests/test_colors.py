"""A setting with a color, which is one of a few that the design has.

Only the GitHub button has them, one for each badge.
"""

import pytest
from editor import GITHUB_NAME, with_settings
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect


def test_choose_a_color(open_editor):
    editor = open_editor()
    editor.click(GITHUB_NAME)
    red, blue = editor.color("Top right", "Red"), editor.color("Top right", "Blue")
    expect(red).to_be_checked()
    blue.click()
    expect(blue).to_be_checked()
    expect(red).not_to_be_checked()
    expect(editor.color("Bottom right", "Yellow")).to_be_checked()  # on its own
    assert editor.file == with_settings(top_color="blue")
    red.click()  # the default isn't in the file
    assert editor.file == with_settings()
    editor.run("undo")
    expect(blue).to_be_checked()
    editor.run("undo")
    expect(red).to_be_checked()
    assert editor.file == DEFAULT_LAYOUT


def test_color_from_the_keyboard(open_editor):
    editor = open_editor()
    editor.place(GITHUB_NAME).focus()
    editor.page.keyboard.press("Enter")
    editor.page.keyboard.press("Tab")
    expect(editor.color("Top right", "Red")).to_be_focused()
    editor.page.keyboard.press("ArrowRight")
    expect(editor.color("Top right", "Orange")).to_be_focused()
    assert editor.file == with_settings(top_color="orange")
    editor.page.keyboard.press("Escape")
    expect(editor.place(GITHUB_NAME)).to_be_focused()


@pytest.mark.parametrize("color", ["mauve", "toString", 3, None])
def test_color_that_there_isnt(open_editor, color):
    """Set by hand. It's the default one, like on the board."""
    layout = with_settings(top_color=color)
    editor = open_editor(layout)
    editor.click(GITHUB_NAME)
    expect(editor.color("Top right", "Red")).to_be_checked()
    assert editor.saves == []
    editor.color("Top right", "Pink").click()
    assert editor.file == with_settings(top_color="pink")
