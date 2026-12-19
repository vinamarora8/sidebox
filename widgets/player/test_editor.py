"""The player's settings: the like button, which needs a Spotify account. The account itself is in
Settings (configurator/tests/test_account.py)."""

import json
import re

import pytest
from editor import Editor
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect

PLAYER_NAME = "Player"
SHOW_LIKE = "Show like button"
ACCOUNT = {"name": "Alex Rivera", "clientId": "3f9a1c27d84b4e6f9b0c5d2e7a8f1b46", "expired": False}
EXPIRED = ACCOUNT | {"expired": True}
CONNECT = "Connect your Spotify account in Settings."


@pytest.fixture
def open_player(open_editor):
    """The editor with the player's settings open, and an account if there's one."""

    def open_it(account: dict | None = None, layout: dict = DEFAULT_LAYOUT) -> Editor:
        editor = open_editor(layout, accounts={"spotify": account} if account else {})
        editor.click(PLAYER_NAME)
        return editor

    return open_it


def with_like(show: bool = True) -> dict:
    """The default layout, with the like button turned on (or off) for the player."""
    return DEFAULT_LAYOUT | {
        "widgets": [
            w | {"settings": {"show_like": show}} if w["type"] == "player" else w
            for w in DEFAULT_LAYOUT["widgets"]
        ]
    }


def heart(editor: Editor):
    return editor.page.locator(".place .player .like")


def note(editor: Editor):
    """The line below the switch"""
    return editor.settings.locator("#show_like-details")


def settings_link(editor: Editor):
    return note(editor).get_by_role("button", name="Settings", exact=True)


@pytest.mark.parametrize("account", [None, EXPIRED], ids=["none", "expired"])
def test_like_button_needs_an_account(open_player, account):
    """It's grayed out, but keeps its value. The line below says where to connect one."""
    editor = open_player(account, with_like())
    switch = editor.switch(SHOW_LIKE)
    expect(switch).to_be_disabled()
    expect(switch).to_be_checked()
    expect(note(editor)).to_have_text(CONNECT)
    # The link is a button, so it gets a space after it
    expect(switch).to_have_accessible_description(re.compile(f"^{CONNECT[:-1]}"))
    expect(settings_link(editor)).to_be_enabled()
    expect(heart(editor)).to_be_hidden()


def test_settings_link(open_player):
    editor = open_player()
    settings_link(editor).click()
    expect(editor.preferences).to_be_visible()
    expect(editor.preferences.get_by_role("button", name="Connect…", exact=True)).to_be_visible()
    editor.preferences.get_by_role("button", name="Done").click()
    expect(editor.preferences).to_be_hidden()
    expect(settings_link(editor)).to_be_focused()  # back where it was


def test_settings_link_with_the_keyboard(open_player):
    """Enter on the player goes to the link, since the switch can't have the focus."""
    editor = open_player()
    editor.place(PLAYER_NAME).focus()
    editor.page.keyboard.press("Enter")
    expect(settings_link(editor)).to_be_focused()
    editor.page.keyboard.press("Enter")
    expect(editor.preferences).to_be_visible()


def test_like_button_with_an_account(open_player):
    editor = open_player(ACCOUNT)
    switch = editor.switch(SHOW_LIKE)
    expect(switch).to_be_enabled()
    expect(switch).not_to_be_checked()
    expect(note(editor)).to_be_empty()
    expect(switch).to_have_accessible_description("")
    expect(heart(editor)).to_be_hidden()
    switch.click()
    expect(heart(editor)).to_be_visible()
    # The editor doesn't know the song, so it's not liked
    expect(heart(editor)).to_have_attribute("aria-pressed", "false")
    assert editor.file == with_like()
    switch.click()
    expect(heart(editor)).to_be_hidden()
    assert editor.file == with_like(False)


def test_heart_follows_the_account(open_player):
    editor = open_player(None, with_like())
    expect(heart(editor)).to_be_hidden()
    editor.mac(f"mac.state.accounts = {{ spotify: {json.dumps(ACCOUNT)} }}")
    expect(editor.switch(SHOW_LIKE)).to_be_enabled()
    expect(note(editor)).to_be_empty()
    expect(heart(editor)).to_be_visible()
    editor.mac("mac.state.accounts.spotify.expired = true")
    expect(editor.switch(SHOW_LIKE)).to_be_disabled()
    expect(note(editor)).to_have_text(CONNECT)
    expect(heart(editor)).to_be_hidden()
    assert editor.saves == []


def test_no_heart_by_default(open_editor):
    """Not on the screen, and not in the library."""
    editor = open_editor(accounts={"spotify": ACCOUNT})
    expect(heart(editor)).to_be_hidden()
    expect(editor.row(PLAYER_NAME).locator(".like")).to_be_hidden()


# --- Artwork behind the widgets ---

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
