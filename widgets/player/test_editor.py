"""The Spotify account in the player's settings, and the sheet that connects it. Nothing of it goes
into the layout."""

import pytest
from playwright.sync_api import expect

PLAYER_NAME = "Player"
CLIENT_ID = "3f9a1c27d84b4e6f9b0c5d2e7a8f1b46"
ACCOUNT = {"name": "Alex Rivera", "clientId": CLIENT_ID, "expired": False}
EXPIRED = ACCOUNT | {"expired": True}


@pytest.fixture
def open_player(open_editor):
    """The editor with the player's settings open, and an account if there's one."""

    def open_it(account: dict | None = None):
        editor = open_editor(accounts={"spotify": account} if account else {})
        editor.click(PLAYER_NAME)
        return editor

    yield open_it


def sheet(editor):
    return editor.page.locator("#spotify")


def in_sheet(editor, label: str):
    return sheet(editor).get_by_role("button", name=label, exact=True)


def client_id(editor):
    return sheet(editor).get_by_role("textbox", name="Client ID")


def expect_row(editor, button: str, details: str) -> None:
    expect(editor.button(button)).to_be_visible()
    expect(editor.settings.locator(".account + p")).to_have_text(details)


def test_connect(open_player):
    editor = open_player()
    expect_row(editor, "Connect…", "Like songs from the sidebox.")
    editor.button("Connect…").click()
    expect(sheet(editor)).to_be_visible()
    expect(sheet(editor).locator("h2")).to_have_text("Connect to Spotify")
    expect(sheet(editor).locator("li")).to_have_count(3)
    client_id(editor).fill(f"  {CLIENT_ID}\n")  # as it's often copied
    in_sheet(editor, "Connect").click()
    expect(sheet(editor)).to_be_hidden()
    expect_row(editor, "Disconnect", "Connected as Alex")
    assert editor.page.evaluate("mac.state.accounts.spotify.clientId") == CLIENT_ID
    assert editor.saves == []


def test_enter_connects(open_player):
    editor = open_player()
    editor.button("Connect…").click()
    client_id(editor).fill(CLIENT_ID)
    client_id(editor).press("Enter")
    expect_row(editor, "Disconnect", "Connected as Alex")


def test_while_spotify_is_open(open_player):
    """The login has its own Cancel, so the sheet waits for it."""
    editor = open_player()
    editor.page.evaluate("void (mac.hold = new Promise((done) => { mac.release = done; }))")
    editor.button("Connect…").click()
    client_id(editor).fill(CLIENT_ID)
    in_sheet(editor, "Connect").click()
    expect(in_sheet(editor, "Connecting…")).to_be_disabled()
    expect(in_sheet(editor, "Cancel")).to_be_disabled()
    expect(editor.button("Connecting…")).to_be_disabled()
    expect_row(editor, "Connecting…", "Finish signing in with Spotify.")
    editor.page.keyboard.press("Escape")
    expect(sheet(editor)).to_be_visible()
    assert "preferences" not in editor.commands
    editor.page.evaluate("mac.release()")
    expect(sheet(editor)).to_be_hidden()
    expect_row(editor, "Disconnect", "Connected as Alex")
    assert "preferences" in editor.commands


@pytest.mark.parametrize("typed", ["", "3f9a1c27", f"{CLIENT_ID}x", "Client ID"])
def test_client_id_that_isnt_one(open_player, typed):
    editor = open_player()
    editor.button("Connect…").click()
    client_id(editor).fill(typed)
    in_sheet(editor, "Connect").click()
    expect(sheet(editor).get_by_role("alert")).to_have_text(
        "Check the Client ID in your app\u2019s settings and paste it again."
    )
    expect(client_id(editor)).to_be_focused()
    assert editor.page.evaluate("mac.state.accounts") == {}


def test_login_that_fails(open_player):
    """The Mac says why, for the user. Trying again clears it."""
    editor = open_player()
    editor.page.evaluate("mac.fail = 'Check your internet connection and try again.'")
    editor.button("Connect…").click()
    client_id(editor).fill(CLIENT_ID)
    in_sheet(editor, "Connect").click()
    alert = sheet(editor).get_by_role("alert")
    expect(alert).to_have_text("Check your internet connection and try again.")
    expect(in_sheet(editor, "Connect")).to_be_enabled()
    expect_row(editor, "Connect…", "Like songs from the sidebox.")
    editor.page.evaluate("mac.fail = null")
    in_sheet(editor, "Connect").click()
    expect(sheet(editor)).to_be_hidden()
    editor.button("Disconnect").click()
    editor.button("Connect…").click()
    expect(alert).to_be_hidden()  # not from the last time


@pytest.mark.parametrize("key", [None, "Escape"])
def test_cancel(open_player, key):
    editor = open_player()
    editor.button("Connect…").click()
    if key:
        editor.page.keyboard.press(key)
    else:
        in_sheet(editor, "Cancel").click()
    expect(sheet(editor)).to_be_hidden()
    expect_row(editor, "Connect…", "Like songs from the sidebox.")


def test_links_open_in_the_browser(open_player):
    editor = open_player()
    editor.button("Connect…").click()
    in_sheet(editor, "Open dashboard…").click()
    sheet(editor).get_by_role("link", name="Manage apps").click()
    assert editor.page.evaluate("mac.opened") == [
        "https://developer.spotify.com/dashboard",
        "https://www.spotify.com/account/apps/",
    ]
    expect(sheet(editor)).to_be_visible()


def test_copy_the_redirect_uri(open_player):
    editor = open_player()
    editor.button("Connect…").click()
    in_sheet(editor, "Copy").click()
    expect(in_sheet(editor, "Copied")).to_be_visible()
    assert editor.page.evaluate("mac.copied") == "sidebox://spotify"
    in_sheet(editor, "Cancel").click()
    editor.button("Connect…").click()
    expect(in_sheet(editor, "Copy")).to_be_visible()


def test_disconnect(open_player):
    editor = open_player(ACCOUNT)
    expect_row(editor, "Disconnect", "Connected as Alex Rivera")
    editor.button("Disconnect").click()
    expect_row(editor, "Connect…", "Like songs from the sidebox.")
    assert editor.page.evaluate("mac.state.accounts") == {}
    assert editor.saves == []


def test_expires_while_open(open_player):
    """The helper marks it in the file."""
    editor = open_player(ACCOUNT)
    editor.mac("mac.state.accounts.spotify.expired = true")
    expect_row(editor, "Reconnect…", "Your Spotify login has expired.")


def test_reconnect(open_player):
    """With the Client ID that the Mac kept, which can still be changed."""
    editor = open_player(EXPIRED)
    expect_row(editor, "Reconnect…", "Your Spotify login has expired.")
    editor.button("Reconnect…").click()
    expect(sheet(editor).locator("h2")).to_have_text("Reconnect to Spotify")
    expect(sheet(editor).locator(".intro")).to_have_text(
        "Your Spotify login has ended. Your Client ID is saved."
    )
    expect(sheet(editor).locator("li:visible")).to_have_count(1)
    expect(sheet(editor).get_by_text("Paste the Client ID")).to_be_hidden()
    expect(client_id(editor)).to_have_value(CLIENT_ID)
    expect(in_sheet(editor, "Create a new one")).to_be_visible()
    other = "0" * 32
    client_id(editor).fill(other)
    in_sheet(editor, "Reconnect").click()
    expect_row(editor, "Disconnect", "Connected as Alex")
    assert editor.page.evaluate("mac.state.accounts.spotify.clientId") == other


def test_reconnect_with_a_new_app(open_player):
    """After the Spotify app was deleted, its Client ID is no good anymore."""
    editor = open_player(EXPIRED)
    editor.button("Reconnect…").click()
    in_sheet(editor, "Create a new one").click()
    expect(sheet(editor).locator("h2")).to_have_text("Connect to Spotify")
    expect(sheet(editor).locator("li:visible")).to_have_count(3)
    expect(in_sheet(editor, "Create a new one")).to_be_hidden()
    expect(client_id(editor)).to_have_value("")
    expect(in_sheet(editor, "Open dashboard…")).to_be_focused()
    other = "0" * 32
    client_id(editor).fill(other)
    in_sheet(editor, "Connect").click()
    expect_row(editor, "Disconnect", "Connected as Alex")
    assert editor.page.evaluate("mac.state.accounts.spotify.clientId") == other


def test_after_a_reconnect_all_steps_again(open_player):
    editor = open_player(EXPIRED)
    editor.button("Reconnect…").click()
    in_sheet(editor, "Cancel").click()
    editor.mac("mac.state.accounts = {}")
    editor.button("Connect…").click()
    expect(sheet(editor).locator("li:visible")).to_have_count(3)
    expect(in_sheet(editor, "Connect")).to_be_visible()
    expect(in_sheet(editor, "Create a new one")).to_be_hidden()
