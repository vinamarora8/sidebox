"""The background controls in the settings of the sidebox itself."""

import json

from editor import SMALLEST, Editor, without
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect

PLAYER = ("player", None)
NO_PLAYER = without(DEFAULT_LAYOUT, PLAYER)
NO_ARTWORK = DEFAULT_LAYOUT | {"background": {"artwork": False}}


def test_it_can_be_reached_in_the_smallest_window(open_dialog):
    editor = open_dialog(
        helper={"kind": "dev", "checkout": "/code"}, firmware={"available": True, "app": "a" * 64}
    )
    editor.page.set_viewport_size(SMALLEST)
    box = editor.preferences.bounding_box()
    assert box["y"] > 52  # the title bar
    assert box["y"] + box["height"] < SMALLEST["height"]
    expect(editor.preferences.get_by_role("button", name="Done")).to_be_in_viewport()
    color(editor).scroll_into_view_if_needed()
    expect(color(editor)).to_be_in_viewport()


NEAR_BLACK, BLUE = "rgb(7, 8, 11)", "rgb(51, 102, 204)"


def color(editor: Editor):
    return editor.preferences.get_by_label("Background", exact=True)


def expect_color(editor: Editor, rgb: str) -> None:
    expect(editor.page.locator("#board .screen")).to_have_css("background-color", rgb)


def test_color_by_default(open_dialog):
    editor = open_dialog(NO_PLAYER)
    expect(color(editor)).to_have_value("#07080b")
    expect_color(editor, NEAR_BLACK)
    assert editor.saves == []


def test_choose_a_color_and_undo(open_dialog):
    editor = open_dialog(NO_PLAYER)
    color(editor).fill("#3366cc")
    expect_color(editor, BLUE)
    assert editor.file == NO_PLAYER | {"background": {"color": "#3366cc"}}
    editor.run("undo")
    expect(color(editor)).to_have_value("#07080b")
    expect_color(editor, NEAR_BLACK)


def preview_blue(editor: Editor):
    color(editor).evaluate("""(well) => {
      well.value = '#3366cc';
      well.dispatchEvent(new Event('input'));
    }""")


def test_replacing_the_file_cancels_the_preview(open_dialog):
    editor = open_dialog(NO_PLAYER)
    preview_blue(editor)
    editor.mac(f"mac.state.layout = {json.dumps(NO_ARTWORK)}")
    expect_color(editor, NEAR_BLACK)
    editor.page.keyboard.press("Escape")
    assert editor.saves == []


def test_it_shows_while_it_is_picked(open_dialog):
    """Saved once the Mac's color picker is closed, or else with the dialog."""
    editor = open_dialog(NO_PLAYER)
    preview_blue(editor)
    expect_color(editor, BLUE)
    assert editor.saves == []
    editor.page.keyboard.press("Escape")
    assert editor.file == NO_PLAYER | {"background": {"color": "#3366cc"}}
    expect_color(editor, BLUE)


def test_the_dialog_shows_it_while_the_art_is_on_the_screen(open_dialog):
    editor = open_dialog()
    color(editor).fill("#3366cc")
    backdrop = expect(editor.page.locator("#backdrop"))
    backdrop.not_to_have_css("background-image", "none")
    expect(color(editor)).to_have_value("#3366cc")
    expect_color(editor, NEAR_BLACK)  # the picked color can't tint the edges of the art
    editor.page.keyboard.press("Escape")
    editor.click("Player")
    editor.switch("Use blurred artwork").click()
    backdrop.to_have_css("background-image", "none")
    expect_color(editor, BLUE)
    assert editor.file == DEFAULT_LAYOUT | {"background": {"color": "#3366cc", "artwork": False}}
