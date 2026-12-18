"""The player's settings: the like button, which needs a Spotify account. The account itself is in
Settings (configurator/tests/test_account.py)."""

import json

import pytest
from editor import Editor
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect

PLAYER_NAME = "Player"
SHOW_LIKE = "Show like button"
ACCOUNT = {"name": "Alex Rivera", "clientId": "3f9a1c27d84b4e6f9b0c5d2e7a8f1b46", "expired": False}
EXPIRED = ACCOUNT | {"expired": True}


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


@pytest.mark.parametrize("account", [None, EXPIRED], ids=["none", "expired"])
def test_like_button_needs_an_account(open_player, account):
    """It's grayed out, but keeps its value."""
    editor = open_player(account, with_like())
    expect(editor.switch(SHOW_LIKE)).to_be_disabled()
    expect(editor.switch(SHOW_LIKE)).to_be_checked()
    expect(heart(editor)).to_be_hidden()


def test_like_button_with_an_account(open_player):
    editor = open_player(ACCOUNT)
    switch = editor.switch(SHOW_LIKE)
    expect(switch).to_be_enabled()
    expect(switch).not_to_be_checked()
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
    expect(heart(editor)).to_be_visible()
    editor.mac("mac.state.accounts.spotify.expired = true")
    expect(editor.switch(SHOW_LIKE)).to_be_disabled()
    expect(heart(editor)).to_be_hidden()
    assert editor.saves == []


def test_no_heart_by_default(open_editor):
    """Not on the screen, and not in the library."""
    editor = open_editor(accounts={"spotify": ACCOUNT})
    expect(heart(editor)).to_be_hidden()
    expect(editor.row(PLAYER_NAME).locator(".like")).to_be_hidden()
