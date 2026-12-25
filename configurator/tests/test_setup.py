"""Setting up a new board: which step the sheet shows, and what its buttons do."""

import re
from pathlib import Path

import pytest
from editor import Editor
from fake_mac import SETUP
from playwright.sync_api import expect

BOARD = "/dev/cu.usbmodem5C0000001"
OTHER = "/dev/cu.usbmodem5C0000002"
UP_TO_DATE = "mac.state.connected = true; mac.state.firmware = { available: false, app: 'abc' }"


@pytest.fixture
def new_board(open_editor):
    """The app on a Mac that never had a sidebox."""

    def open_it(**setup) -> Editor:
        editor = open_editor(
            connected=False,
            helper={"kind": "stopped"},
            firmware={"app": "abc"},
            setup=SETUP | setup,
        )
        editor.settle()
        return editor

    return open_it


def sheet(editor: Editor):
    return editor.page.locator("#setup")


def button(editor: Editor, label: str):
    return sheet(editor).get_by_role("button", name=label, exact=True)


def change(editor: Editor, script: str) -> None:
    """Something happens on the Mac. `setup` is what it says about the setup."""
    editor.mac(f"const setup = mac.state.setup; {script}")


def expect_step(editor: Editor, title: str, now: str = "") -> None:
    expect(sheet(editor).locator("h2")).to_have_text(title)
    if now:
        expect(sheet(editor).locator("#setup-now")).to_have_text(now)


def fail(editor: Editor, reason: str, found: str = "") -> None:
    change(
        editor,
        f"""
        delete setup.installing;
        setup.failure = {{
          port: '{BOARD}', reason: '{reason}', found: '{found}',
          error: 'No luck.', details: 'Log\\n',
        }}
        """,
    )


# --- From new to ready --------------------------------------------------------------------------


def test_every_step(new_board):
    editor = new_board()
    editor.expect_status("Not set up")
    expect_step(editor, "Set up your sidebox", "Looking for your sidebox…")
    expect(button(editor, "Install")).to_be_disabled()

    change(editor, f"setup.boards = ['{BOARD}']")
    expect_step(editor, "Set up your sidebox", "USB device found")
    button(editor, "Install").click()
    expect_step(editor, "Installing Sidebox", "Checking the sidebox…")
    assert editor.page.evaluate("mac.installs") == [BOARD]
    assert sheet(editor).get_by_role("button").count() == 0

    change(editor, "setup.installing = { percent: 42 }")
    expect_step(editor, "Installing Sidebox", "Installing… 42%")
    expect(sheet(editor).get_by_role("progressbar")).to_have_attribute("aria-valuenow", "42")
    change(editor, "setup.installing = { percent: 100 }")
    expect_step(editor, "Installing Sidebox", "Starting it up…")

    change(editor, "delete setup.installing; setup.installed = true")
    expect_step(editor, "Now move the cable", "Waiting for your sidebox…")
    expect(sheet(editor).get_by_role("progressbar")).to_be_hidden()
    change(editor, "setup.boards = []")
    expect_step(editor, "Now move the cable")
    change(editor, "setup.sidebox = true")
    expect_step(editor, "Connecting to your sidebox", "Connecting…")
    change(editor, "mac.state.connected = true")  # it hasn't said yet which firmware it runs
    expect_step(editor, "Connecting to your sidebox")

    change(editor, f"{UP_TO_DATE}; setup.first = setup.installed = false")
    expect_step(editor, "Your sidebox is ready", "Connected")
    change(
        editor, "mac.state.connected = setup.sidebox = false; delete mac.state.firmware.available"
    )
    expect_step(editor, "Your sidebox is ready")
    button(editor, "Choose widgets").click()
    expect(sheet(editor)).to_be_hidden()


def test_only_for_the_first_one(open_editor):
    for setup in (None, SETUP | {"first": False}):
        editor = open_editor(connected=False, setup=setup)
        editor.settle()
        expect(sheet(editor)).to_be_hidden()
        editor.expect_status("Not connected")


def test_a_board_that_has_sidebox_already(new_board):
    editor = new_board(boards=[BOARD])
    change(editor, "setup.sidebox = true")
    expect_step(editor, "Connecting to your sidebox")
    change(editor, UP_TO_DATE)
    expect_step(editor, "Your sidebox is ready")


def test_where_the_user_left(new_board):
    expect_step(new_board(installed=True, boards=[BOARD]), "Now move the cable")


# --- Leaving ------------------------------------------------------------------------------------


@pytest.mark.parametrize("leave", ["button", "Escape"])
def test_not_now(new_board, leave: str):
    editor = new_board()
    assert editor.commands == []  # the keys and the toolbar are for the sheet
    if leave == "button":
        button(editor, "Not now").click()
    else:
        editor.page.keyboard.press("Escape")
    expect(sheet(editor)).to_be_hidden()
    assert "preferences" in editor.commands
    change(editor, f"setup.boards = ['{BOARD}']")
    expect(sheet(editor)).to_be_hidden()  # it doesn't come back by itself


def test_stays_open_while_installing(new_board):
    editor = new_board(installing={"percent": 3})
    editor.page.keyboard.press("Escape")
    editor.page.keyboard.press("Escape")
    expect(sheet(editor)).to_be_visible()


# --- What can go wrong --------------------------------------------------------------------------


def test_tips(new_board):
    editor = new_board()
    button(editor, "It isn\u2019t showing up").click()
    expect_step(editor, "Can\u2019t find your sidebox?", "Still looking…")
    button(editor, "Get help…").click()
    [page] = editor.page.evaluate("mac.opened")
    assert page.endswith("/docs/troubleshooting.md#the-mac-cant-find-it")
    change(editor, f"setup.boards = ['{BOARD}']")
    expect_step(editor, "Set up your sidebox", "USB device found")
    change(editor, "setup.boards = []")
    expect_step(editor, "Set up your sidebox", "Looking for your sidebox…")

    change(editor, "setup.installed = true")
    button(editor, "It isn\u2019t connecting").click()
    expect_step(editor, "Not connecting?")
    change(editor, "setup.sidebox = true")
    expect_step(editor, "Connecting to your sidebox")


def test_help_has_every_part(new_board):
    """The links go to headings in docs/troubleshooting.md."""
    docs = (Path(__file__).parents[2] / "docs/troubleshooting.md").read_text()
    headings = [line.lstrip("# ").lower() for line in docs.splitlines() if line.startswith("#")]
    anchors = {re.sub(r"[^\w -]", "", heading).replace(" ", "-") for heading in headings}
    parts = new_board().page.evaluate(
        "Object.values(STEPS).map((step) => step.helpPart).filter(Boolean)"
    )
    assert parts and set(parts) <= anchors


def test_two_devices(new_board):
    editor = new_board(boards=[BOARD, OTHER])
    expect_step(editor, "Set up your sidebox", "More than one USB device found")
    expect(button(editor, "Install")).to_be_disabled()
    change(editor, f"setup.boards = ['{OTHER}']")
    button(editor, "Install").click()
    assert editor.page.evaluate("mac.installs") == [OTHER]


def test_wrong_device(new_board):
    """Over once it's unplugged. The next one gets a new chance."""
    editor = new_board(boards=[BOARD])
    fail(editor, "other_chip", "ESP32-S3")
    expect_step(editor, "This isn\u2019t a supported display", "Found an ESP32-S3")
    expect(button(editor, "Install")).to_be_disabled()
    change(editor, "setup.boards = []")
    expect_step(editor, "Set up your sidebox")
    change(editor, f"setup.boards = ['{OTHER}']")
    expect_step(editor, "Set up your sidebox", "USB device found")
    expect(button(editor, "Install")).to_be_enabled()


def test_newer_chip(new_board):
    editor = new_board(boards=[BOARD])
    fail(editor, "version", "ESP32-P4 v3.1")
    expect_step(editor, "This sidebox isn\u2019t supported yet", "Found an ESP32-P4 v3.1")
    button(editor, "Close").click()
    expect(sheet(editor)).to_be_hidden()


def test_needs_its_buttons(new_board):
    editor = new_board(boards=[BOARD])
    fail(editor, "no_answer")
    expect_step(editor, "Start install mode", "No answer from the sidebox")
    expect(sheet(editor).get_by_text("RESET", exact=True).last).to_be_visible()
    button(editor, "Try again").click()
    expect_step(editor, "Installing Sidebox", "Checking the sidebox…")


def test_unplugged_while_installing(new_board):
    editor = new_board(installing={"percent": 60})
    fail(editor, "lost")
    expect_step(editor, "The installation was interrupted", "Lost the connection")
    expect(button(editor, "Install")).to_be_disabled()
    change(editor, f"setup.boards = ['{BOARD}']")
    expect_step(editor, "The installation was interrupted")
    button(editor, "Install").click()
    expect_step(editor, "Installing Sidebox")


@pytest.mark.parametrize(
    ("reason", "now"),
    [
        ("failed", "Installation didn\u2019t finish"),
        ("not_intact", "The firmware didn\u2019t arrive intact"),
        ("something new", "Installation didn\u2019t finish"),
    ],
)
def test_failed(new_board, reason: str, now: str):
    editor = new_board(boards=[BOARD])
    fail(editor, reason)
    expect_step(editor, "Couldn\u2019t install Sidebox", now)
    button(editor, "Copy details").click()
    expect(button(editor, "Copied")).to_be_visible()
    assert editor.page.evaluate("mac.copied") == "Log\n\nNo luck."
    expect(button(editor, "Try again")).to_be_enabled()


def test_helper_is_off(new_board):
    editor = new_board(installed=True, helperOff=True)
    expect_step(editor, "Now move the cable")  # first things first
    change(editor, "setup.sidebox = true")
    expect_step(editor, "Let Sidebox run in the background", "Turn on Sidebox")
    button(editor, "Open Login Items").click()
    assert editor.page.evaluate("mac.opened") == ["Login Items"]
    change(editor, "setup.helperOff = false")
    expect_step(editor, "Connecting to your sidebox")


# --- Again, from the menu -----------------------------------------------------------------------


@pytest.fixture
def reinstall(open_editor):
    """The sheet, opened from the app's menu with a sidebox that's connected."""

    def open_it(**setup) -> Editor:
        editor = open_editor(
            firmware={"available": False, "board": "abc", "app": "abc"},
            setup=SETUP | {"first": False} | setup,
        )
        editor.settle()
        editor.run("install")
        return editor

    return open_it


def test_reinstall(reinstall):
    """What's on the board already doesn't count, also with both cables plugged in."""
    editor = reinstall(sidebox=True)
    assert editor.commands == []  # the keys and the toolbar are for the sheet
    expect_step(editor, "Reinstall Sidebox", "Looking for your sidebox…")
    expect(button(editor, "Reinstall")).to_be_disabled()
    change(editor, f"setup.boards = ['{BOARD}']")
    expect_step(editor, "Reinstall Sidebox", "USB device found")
    button(editor, "Reinstall").click()
    expect_step(editor, "Installing Sidebox", "Checking the sidebox…")

    gone = "mac.state.connected = setup.sidebox = false; mac.state.firmware = { app: 'abc' }"
    change(editor, f"{gone}; setup.installing = {{ percent: 42 }}")
    expect_step(editor, "Installing Sidebox", "Installing… 42%")
    change(editor, "delete setup.installing; setup.installed = true")
    expect_step(editor, "Now move the cable")
    change(editor, "setup.boards = []; setup.sidebox = true")
    expect_step(editor, "Connecting to your sidebox")
    change(editor, f"{UP_TO_DATE}; setup.installed = false")
    expect_step(editor, "Your sidebox is ready", "Connected")
    button(editor, "Done").click()
    expect(sheet(editor)).to_be_hidden()

    editor.run("install")
    expect_step(editor, "Reinstall Sidebox")  # from the start


@pytest.mark.parametrize("leave", ["button", "Escape"])
def test_cancel_reinstalling(reinstall, leave: str):
    editor = reinstall()
    if leave == "button":
        button(editor, "Cancel").click()
    else:
        editor.page.keyboard.press("Escape")
    expect(sheet(editor)).to_be_hidden()
    assert "install" in editor.commands


def test_reinstalling_fails(reinstall):
    editor = reinstall(sidebox=True, boards=[BOARD])
    button(editor, "Reinstall").click()
    fail(editor, "no_answer")
    expect_step(editor, "Start install mode")  # and not that it's connected
    button(editor, "Close").click()
    expect(sheet(editor)).to_be_hidden()
    editor.run("install")
    expect_step(editor, "Reinstall Sidebox", "USB device found")  # that failure is over


def test_reinstall_after_leaving_the_setup(new_board):
    editor = new_board()
    button(editor, "Not now").click()
    editor.run("install")
    expect_step(editor, "Reinstall Sidebox")


def test_reinstall_with_settings_open(reinstall):
    """That's where someone may look for it first. One sheet at a time, though."""
    editor = reinstall()
    button(editor, "Cancel").click()
    editor.run("preferences")
    assert "install" in editor.commands
    editor.run("install")
    expect_step(editor, "Reinstall Sidebox")
    expect(editor.preferences).to_be_hidden()
    button(editor, "Cancel").click()
    expect(sheet(editor)).to_be_hidden()
    expect(editor.preferences).to_be_hidden()


def test_when_reinstalling_is_possible(open_editor):
    editor = open_editor(setup=SETUP | {"first": False}, connected=False)
    assert "install" in editor.commands  # that's when it's needed most
    editor.mac("mac.state.error = 'clock and mute overlap'")
    assert "install" in editor.commands
    editor.mac("mac.state.firmware = { progress: 'Sending firmware (42%)' }")
    assert "install" not in editor.commands
    editor.run("install")  # clicked just before the update started
    editor.settle()
    expect(sheet(editor)).to_be_hidden()
    editor.mac("mac.state.firmware = null; mac.state.setup = null")  # Sidebox Dev has no firmware
    assert "install" not in editor.commands


# --- How it looks -------------------------------------------------------------------------------


def every_step(editor: Editor, width: int, height: int) -> list[dict]:
    """How high things are in each step. With all that a step could need, whatever it is."""
    editor.page.set_viewport_size({"width": width, "height": height})
    return editor.page.evaluate(
        """Object.keys(STEPS).map((step) => {
          setup.failure = { found: 'ESP32-S3' };
          setup.installing = step === 'installing' ? { percent: 42 } : undefined;
          showStep(step);
          const { top, bottom, height } = setupSheet.getBoundingClientRect();
          const picture = setupSheet.querySelector('.picture').getBoundingClientRect().height;
          return { step, top, bottom, height, picture, content: setupSheet.scrollHeight };
        })"""
    )


def test_same_height_in_every_step(new_board):
    """So that the buttons stay where they are."""
    editor = new_board(boards=[BOARD])
    heights = {it["height"] for it in every_step(editor, 1258, 878)}
    editor.page.evaluate("isReinstall = true; setupStep = null")
    heights |= {it["height"] for it in every_step(editor, 1258, 878)}
    assert len(heights) == 1


def test_fits_the_smallest_window(new_board):
    """As in configurator/mac/EditorWindow.swift. It isn't under the title bar either."""
    for it in every_step(new_board(boards=[BOARD]), 860, 466):
        assert it["top"] >= 52 and it["bottom"] <= 466, it
        assert it["content"] <= it["height"] and it["picture"] > 100, it
