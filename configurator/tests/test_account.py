"""The Spotify account in Settings, and the sheet that connects it. It's the same for every widget,
and nothing of it goes into the layout."""

import pytest
from editor import Editor
from playwright.sync_api import expect

CLIENT_ID = "3f9a1c27d84b4e6f9b0c5d2e7a8f1b46"
ACCOUNT = {"name": "Alex Rivera", "clientId": CLIENT_ID, "expired": False}
EXPIRED = ACCOUNT | {"expired": True}


@pytest.fixture
def open_settings(open_editor):
    """The editor with Settings open, and an account if there's one."""

    def open_it(account: dict | None = None) -> Editor:
        editor = open_editor(accounts={"spotify": account} if account else {})
        editor.settle()
        editor.run("preferences")
        expect(editor.preferences).to_be_visible()
        return editor

    return open_it


def row(editor: Editor, label: str):
    """The account's button in Settings."""
    return editor.preferences.get_by_role("button", name=label, exact=True)


def expect_row(editor: Editor, button: str, details: str) -> None:
    expect(row(editor, button)).to_be_visible()
    expect(editor.page.locator("#spotify-account-details")).to_have_text(details)


def sheet(editor: Editor):
    return editor.page.locator("#spotify")


def in_sheet(editor: Editor, label: str):
    return sheet(editor).get_by_role("button", name=label, exact=True)


def client_id(editor: Editor):
    return sheet(editor).get_by_role("textbox", name="Client ID")


def expect_back_in_settings(editor: Editor) -> None:
    """The sheet took the place of Settings, and gives it back."""
    expect(sheet(editor)).to_be_hidden()
    expect(editor.preferences).to_be_visible()
    expect(editor.preferences.get_by_role("button", name="Done")).to_be_focused()


# --- Connecting ---------------------------------------------------------------------------------


def test_connect(open_settings):
    editor = open_settings()
    expect_row(editor, "Connect…", "Like songs from the sidebox.")
    row(editor, "Connect…").click()
    expect(sheet(editor)).to_be_visible()
    expect(editor.preferences).to_be_hidden()  # one at a time
    expect(sheet(editor).locator("h2")).to_have_text("Connect to Spotify")
    expect(sheet(editor).locator("li")).to_have_count(3)
    client_id(editor).fill(f"  {CLIENT_ID}\n")  # as it's often copied
    in_sheet(editor, "Connect").click()
    expect_back_in_settings(editor)
    expect_row(editor, "Disconnect", "Connected as Alex")
    assert editor.page.evaluate("mac.state.accounts.spotify.clientId") == CLIENT_ID
    assert editor.saves == []


def test_enter_connects(open_settings):
    editor = open_settings()
    row(editor, "Connect…").click()
    client_id(editor).fill(CLIENT_ID)
    client_id(editor).press("Enter")
    expect_back_in_settings(editor)
    expect_row(editor, "Disconnect", "Connected as Alex")


def test_while_spotify_is_open(open_settings):
    """The login has its own Cancel, so the sheet waits for it."""
    editor = open_settings()
    editor.page.evaluate("void (mac.hold = new Promise((done) => { mac.release = done; }))")
    row(editor, "Connect…").click()
    client_id(editor).fill(CLIENT_ID)
    in_sheet(editor, "Connect").click()
    expect(in_sheet(editor, "Connecting…")).to_be_disabled()
    expect(in_sheet(editor, "Cancel")).to_be_disabled()
    editor.page.keyboard.press("Escape")
    expect(sheet(editor)).to_be_visible()
    expect(editor.preferences).to_be_hidden()
    assert "preferences" not in editor.commands
    editor.page.evaluate("mac.release()")
    expect_back_in_settings(editor)
    expect_row(editor, "Disconnect", "Connected as Alex")
    assert "preferences" not in editor.commands  # it's open already
    editor.page.keyboard.press("Escape")
    expect(editor.preferences).to_be_hidden()
    assert "preferences" in editor.commands


@pytest.mark.parametrize("typed", ["", "3f9a1c27", f"{CLIENT_ID}x", "Client ID"])
def test_client_id_that_isnt_one(open_settings, typed):
    editor = open_settings()
    row(editor, "Connect…").click()
    client_id(editor).fill(typed)
    in_sheet(editor, "Connect").click()
    expect(sheet(editor).get_by_role("alert")).to_have_text(
        "Check the Client ID in your app\u2019s settings and paste it again."
    )
    expect(client_id(editor)).to_be_focused()
    assert editor.page.evaluate("mac.state.accounts") == {}


def test_login_that_fails(open_settings):
    """The Mac says why, for the user. Trying again clears it."""
    editor = open_settings()
    editor.page.evaluate("mac.fail = 'Check your internet connection and try again.'")
    row(editor, "Connect…").click()
    client_id(editor).fill(CLIENT_ID)
    in_sheet(editor, "Connect").click()
    alert = sheet(editor).get_by_role("alert")
    expect(alert).to_have_text("Check your internet connection and try again.")
    expect(in_sheet(editor, "Connect")).to_be_enabled()
    expect(editor.preferences).to_be_hidden()
    editor.page.evaluate("mac.fail = null")
    in_sheet(editor, "Connect").click()
    expect_back_in_settings(editor)
    row(editor, "Disconnect").click()
    row(editor, "Connect…").click()
    expect(alert).to_be_hidden()  # not from the last time


@pytest.mark.parametrize("key", [None, "Escape"])
def test_cancel(open_settings, key):
    editor = open_settings()
    row(editor, "Connect…").click()
    if key:
        editor.page.keyboard.press(key)
    else:
        in_sheet(editor, "Cancel").click()
    expect_back_in_settings(editor)
    expect_row(editor, "Connect…", "Like songs from the sidebox.")
    editor.page.keyboard.press("Escape")  # and then Settings
    expect(editor.preferences).to_be_hidden()
    assert "preferences" in editor.commands


def test_links_open_in_the_browser(open_settings):
    editor = open_settings()
    row(editor, "Connect…").click()
    in_sheet(editor, "Open dashboard…").click()
    sheet(editor).get_by_role("link", name="Manage apps").click()
    assert editor.page.evaluate("mac.opened") == [
        "https://developer.spotify.com/dashboard",
        "https://www.spotify.com/account/apps/",
    ]
    expect(sheet(editor)).to_be_visible()


def test_copy_the_redirect_uri(open_settings):
    editor = open_settings()
    row(editor, "Connect…").click()
    in_sheet(editor, "Copy").click()
    expect(in_sheet(editor, "Copied")).to_be_visible()
    assert editor.page.evaluate("mac.copied") == "sidebox://spotify"
    in_sheet(editor, "Cancel").click()
    row(editor, "Connect…").click()
    expect(in_sheet(editor, "Copy")).to_be_visible()


# --- Once it's connected ------------------------------------------------------------------------


def test_disconnect(open_settings):
    editor = open_settings(ACCOUNT)
    expect_row(editor, "Disconnect", "Connected as Alex Rivera")
    row(editor, "Disconnect").click()
    expect_row(editor, "Connect…", "Like songs from the sidebox.")
    expect(editor.preferences).to_be_visible()
    assert editor.page.evaluate("mac.state.accounts") == {}
    assert editor.saves == []


def test_expires_while_open(open_settings):
    """The helper marks it in the file."""
    editor = open_settings(ACCOUNT)
    editor.mac("mac.state.accounts.spotify.expired = true")
    expect_row(editor, "Reconnect…", "Your Spotify login has expired.")


def test_reconnect(open_settings):
    """With the Client ID that the Mac kept, which can still be changed."""
    editor = open_settings(EXPIRED)
    expect_row(editor, "Reconnect…", "Your Spotify login has expired.")
    row(editor, "Reconnect…").click()
    expect(editor.preferences).to_be_hidden()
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
    expect_back_in_settings(editor)
    expect_row(editor, "Disconnect", "Connected as Alex")
    assert editor.page.evaluate("mac.state.accounts.spotify.clientId") == other


def test_reconnect_with_a_new_app(open_settings):
    """After the Spotify app was deleted, its Client ID is no good anymore."""
    editor = open_settings(EXPIRED)
    row(editor, "Reconnect…").click()
    in_sheet(editor, "Create a new one").click()
    expect(sheet(editor).locator("h2")).to_have_text("Connect to Spotify")
    expect(sheet(editor).locator("li:visible")).to_have_count(3)
    expect(in_sheet(editor, "Create a new one")).to_be_hidden()
    expect(client_id(editor)).to_have_value("")
    expect(in_sheet(editor, "Open dashboard…")).to_be_focused()
    other = "0" * 32
    client_id(editor).fill(other)
    in_sheet(editor, "Connect").click()
    expect_back_in_settings(editor)
    expect_row(editor, "Disconnect", "Connected as Alex")
    assert editor.page.evaluate("mac.state.accounts.spotify.clientId") == other


def test_after_a_reconnect_all_steps_again(open_settings):
    editor = open_settings(EXPIRED)
    row(editor, "Reconnect…").click()
    in_sheet(editor, "Cancel").click()
    editor.mac("mac.state.accounts = {}")
    row(editor, "Connect…").click()
    expect(sheet(editor).locator("li:visible")).to_have_count(3)
    expect(in_sheet(editor, "Connect")).to_be_visible()
    expect(in_sheet(editor, "Create a new one")).to_be_hidden()


# --- Not in a widget's settings -----------------------------------------------------------------


def test_not_in_the_players_settings(open_editor):
    """Connecting and disconnecting stay in the main Settings dialog."""
    editor = open_editor(accounts={"spotify": ACCOUNT})
    editor.click("Player")
    expect(editor.settings).not_to_contain_text(ACCOUNT["name"])
    expect(editor.switch("Show like button")).to_be_enabled()
    expect(editor.settings.get_by_role("button")).to_have_count(0)
