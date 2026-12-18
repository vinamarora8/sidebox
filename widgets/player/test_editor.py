"""What the player changes in the editor: the art behind all widgets, like on the board."""

from editor import Editor
from playwright.sync_api import expect

PLAYER = {"type": "player", "x": 24, "y": 24, "w": 532, "h": 322}
TWO_PLAYERS = {"widgets": [PLAYER, {**PLAYER, "name": "player-2", "y": 374}]}


def expect_art(editor: Editor, shown: bool) -> None:
    backdrop = expect(editor.page.locator("#backdrop"))
    if shown:
        backdrop.not_to_have_css("background-image", "none")
    else:
        backdrop.to_have_css("background-image", "none")


def test_art_only_while_there_is_a_player(open_editor):
    editor = open_editor()
    expect_art(editor, True)
    editor.drag_to_library("Player")
    expect_art(editor, False)  # already shows how it will be
    editor.page.mouse.up()
    expect_art(editor, False)
    editor.run("undo")
    expect_art(editor, True)


def test_art_stays_while_one_of_two_players_is_left(open_editor):
    editor = open_editor(TWO_PLAYERS)
    editor.drag_to_library("Player")
    editor.page.mouse.up()
    assert len(editor.file["widgets"]) == 1
    expect_art(editor, True)
