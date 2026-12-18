"""The background controls in the settings of the sidebox itself."""

import json

from editor import BY_HAND, SMALLEST, Editor, without
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect

PLAYER = ("player", None)
NO_PLAYER = without(DEFAULT_LAYOUT, PLAYER)
NO_ARTWORK = DEFAULT_LAYOUT | {"background": {"artwork": False}}


def artwork(editor: Editor):
    return editor.preferences.get_by_role("switch", name="Use blurred Spotify artwork")


def expect_art(editor: Editor, shown: bool) -> None:
    """Behind the widgets. The player has its own either way."""
    backdrop = expect(editor.page.locator("#backdrop"))
    if shown:
        backdrop.not_to_have_css("background-image", "none")
    else:
        backdrop.to_have_css("background-image", "none")
    expect(editor.page.locator(".place .player .art-img")).not_to_have_css(
        "background-image", "none"
    )


# --- The artwork --------------------------------------------------------------------------------


def test_artwork_is_on_by_default(open_dialog):
    editor = open_dialog()
    expect(artwork(editor)).to_be_checked()
    expect_art(editor, True)


def test_turning_it_off_and_undo(open_dialog):
    editor = open_dialog()
    artwork(editor).click()
    expect(artwork(editor)).not_to_be_checked()
    assert editor.file == NO_ARTWORK
    expect_art(editor, False)
    artwork(editor).click()
    assert editor.file == DEFAULT_LAYOUT | {"background": {"artwork": True}}
    expect_art(editor, True)
    editor.run("undo")
    expect(artwork(editor)).not_to_be_checked()
    expect_art(editor, False)
    editor.run("undo")
    assert editor.file == DEFAULT_LAYOUT


def test_no_art_without_a_player(open_dialog):
    editor = open_dialog(NO_PLAYER)
    expect(artwork(editor)).to_be_hidden()
    expect(editor.page.locator("#backdrop")).to_have_css("background-image", "none")


def test_the_choice_stays_while_there_is_no_player(open_editor):
    editor = open_editor(NO_ARTWORK)
    editor.place("Player").focus()
    editor.page.keyboard.press("Delete")
    assert editor.file == NO_PLAYER | {"background": {"artwork": False}}
    editor.run("preferences")
    expect(artwork(editor)).to_be_hidden()
    editor.page.keyboard.press("Escape")
    editor.run("undo")  # the player is back
    editor.run("preferences")
    expect(artwork(editor)).not_to_be_checked()
    expect_art(editor, False)


def test_other_fields_stay(open_dialog):
    """Ones that the page doesn't know, e.g. from a newer app."""
    editor = open_dialog(DEFAULT_LAYOUT | {"background": {"future": 1}})
    artwork(editor).click()
    assert editor.file == DEFAULT_LAYOUT | {"background": {"future": 1, "artwork": False}}


def test_reset_keeps_it(open_editor):
    editor = open_editor(without(NO_ARTWORK, ("github", None)))
    editor.run("reset")
    assert editor.file == NO_ARTWORK


def test_the_file_changes_while_it_is_open(open_dialog):
    editor = open_dialog()
    editor.mac(f"mac.state.layout = {json.dumps(NO_ARTWORK)}")
    expect(artwork(editor)).not_to_be_checked()
    expect_art(editor, False)
    editor.mac(f"mac.state.layout = {json.dumps(BY_HAND)}")  # no player
    expect(artwork(editor)).to_be_hidden()
    editor.mac(f"mac.state.layout = {json.dumps(NO_ARTWORK)}")
    editor.mac("mac.state.error = 'not valid JSON'")
    expect(artwork(editor)).to_be_disabled()


def test_it_can_be_reached_in_the_smallest_window(open_dialog):
    editor = open_dialog(
        helper={"kind": "dev", "checkout": "/code"}, firmware={"available": True, "app": "a" * 64}
    )
    editor.page.set_viewport_size(SMALLEST)
    box = editor.preferences.bounding_box()
    assert box["y"] > 52  # the title bar
    assert box["y"] + box["height"] < SMALLEST["height"]
    expect(editor.preferences.get_by_role("button", name="Done")).to_be_in_viewport()
    artwork(editor).scroll_into_view_if_needed()
    artwork(editor).click()
    assert editor.file == NO_ARTWORK
