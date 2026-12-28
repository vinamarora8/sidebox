"""The dialog with the settings of the sidebox itself: opening it, the rotation, the FPS counter."""

import json

import pytest
from editor import BY_HAND, GITHUB_NAME, MIC_NAME, SMALLEST, SWAPPED, Editor
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect

# Where the cable is, for each rotation
SIDES = {
    0: "Cable on the right",
    90: "Cable at the top",
    180: "Cable on the left",
    270: "Cable at the bottom",
}

# Firmware hashes, as long as real ones. The page shows their first 12 characters
APP = "5272226bc56b".ljust(64, "0")
OLD = "80653975481c".ljust(64, "1")


def side(editor: Editor, rotation: int):
    return editor.preferences.get_by_role("radio", name=SIDES[rotation])


def fps_counter(editor: Editor):
    return editor.preferences.get_by_role("switch", name="FPS counter")


# --- Opening and closing it ---------------------------------------------------------------------


@pytest.mark.parametrize("key", ["Escape", "Enter"])
def test_open_and_close(open_dialog, key):
    editor = open_dialog()
    assert "preferences" not in editor.commands  # it's open already
    editor.run("preferences")
    editor.page.keyboard.press(key)
    expect(editor.preferences).to_be_hidden()
    assert "preferences" in editor.commands
    editor.run("preferences")
    editor.preferences.get_by_role("button", name="Done").click()
    expect(editor.preferences).to_be_hidden()
    assert editor.saves == []


def test_it_fits_into_the_smallest_window(open_dialog):
    """Also with all of its rows. Those scroll, but the title and Done don't."""
    editor = open_dialog(helper={"kind": "stopped"}, connected=False, firmware={"app": APP})
    editor.page.set_viewport_size(SMALLEST)
    box = editor.preferences.bounding_box()
    assert box["y"] > 52  # the title bar
    assert box["y"] + box["height"] < SMALLEST["height"]
    assert editor.preferences.evaluate("(dialog) => dialog.scrollHeight <= dialog.clientHeight")


def test_not_while_dragging(open_editor):
    editor = open_editor()
    editor.drag(MIC_NAME, 590, 570)
    editor.run("preferences")
    expect(editor.preferences).to_be_hidden()
    editor.page.mouse.up()
    assert editor.saves == [SWAPPED]


def test_keys_are_not_for_the_widget_behind_it(open_editor):
    editor = open_editor()
    editor.click(GITHUB_NAME)
    editor.run("preferences")
    for key in ("Delete", "ArrowUp"):
        editor.page.keyboard.press(key)
    assert editor.saves == []
    editor.page.keyboard.press("Escape")
    expect(editor.page.locator(".selected")).to_have_count(1)


def test_with_the_keyboard(open_dialog):
    """From Done, which has the focus at first, backwards through all of it."""
    editor = open_dialog()
    editor.page.keyboard.press("Shift+Tab")
    expect(editor.preferences.get_by_role("button", name="Connect…")).to_be_focused()
    editor.page.keyboard.press("Shift+Tab")
    editor.page.keyboard.press("Space")
    editor.page.keyboard.press("Shift+Tab")
    editor.page.keyboard.press("ArrowRight")
    assert editor.file == DEFAULT_LAYOUT | {"show_fps": True, "rotation": 90}
    expect(side(editor, 90)).to_be_focused()


# --- The settings -------------------------------------------------------------------------------


def test_rotation(open_dialog):
    editor = open_dialog()
    before = editor.shown()
    expect(side(editor, 0)).to_be_checked()
    for rotation in (90, 180, 270, 0):
        side(editor, rotation).click()
        expect(side(editor, rotation)).to_be_checked()
    assert editor.saves == [DEFAULT_LAYOUT | {"rotation": r} for r in (90, 180, 270, 0)]
    side(editor, 0).click()  # it's that one already
    assert len(editor.saves) == 4
    editor.run("undo")
    expect(side(editor, 270)).to_be_checked()
    assert editor.shown() == before  # here, everything stays upright


def test_the_cable_is_drawn_where_it_is_said_to_be(open_dialog):
    editor = open_dialog()
    for rotation, (x, y) in {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}.items():
        button = editor.preferences.locator(f".side:has([value='{rotation}'])")
        box, cable = button.bounding_box(), button.locator("path").bounding_box()
        off = [
            cable[at] + cable[size] / 2 - box[at] - box[size] / 2
            for at, size in (("x", "width"), ("y", "height"))
        ]
        assert [round(distance / 8) for distance in off] == [x, y]


def test_fps_counter(open_dialog):
    editor = open_dialog()
    expect(fps_counter(editor)).not_to_be_checked()
    fps_counter(editor).click()
    assert editor.file == DEFAULT_LAYOUT | {"show_fps": True}
    fps_counter(editor).click()
    assert editor.file == DEFAULT_LAYOUT | {"show_fps": False}
    editor.run("undo")
    expect(fps_counter(editor)).to_be_checked()


def test_reset_and_moving_keep_them(open_editor):
    ours = {"rotation": 90, "show_fps": True}
    editor = open_editor(DEFAULT_LAYOUT | ours)
    assert "reset" not in editor.commands
    editor.drop(MIC_NAME, 590, 570)
    assert editor.file == SWAPPED | ours
    editor.run("reset")
    assert editor.file == DEFAULT_LAYOUT | ours


def test_reset(open_dialog):
    """The last row, so that it's not clicked by accident."""
    ours = {"rotation": 90, "show_fps": True}
    editor = open_dialog(
        SWAPPED | ours, helper={"kind": "stopped"}, connected=False, firmware={"app": APP}
    )
    expect(editor.preferences.locator(".setting:visible").last).to_contain_text("Default layout")
    button = editor.preferences.get_by_role("button", name="Reset")
    button.click()
    assert editor.file == DEFAULT_LAYOUT | ours
    expect(editor.preferences).to_be_visible()
    expect(button).to_be_disabled()
    editor.run("undo")
    assert editor.file == SWAPPED | ours
    expect(button).to_be_enabled()
    button.click()
    editor.page.keyboard.press("Enter")  # Done has the focus
    expect(editor.preferences).to_be_hidden()


def test_the_file_changes_while_it_is_open(open_dialog):
    editor = open_dialog()
    editor.mac(f"mac.state.layout = {json.dumps(BY_HAND | {'rotation': 180, 'show_fps': True})}")
    expect(side(editor, 180)).to_be_checked()
    expect(fps_counter(editor)).to_be_checked()
    editor.mac("mac.state.error = 'not valid JSON'")  # a change would overwrite what's in there
    expect(fps_counter(editor)).to_be_disabled()
    for rotation in SIDES:
        expect(side(editor, rotation)).to_be_disabled()
    expect(editor.preferences.get_by_role("button", name="Reset")).to_be_disabled()
    expect(editor.preferences.get_by_role("button", name="Done")).to_be_enabled()


@pytest.mark.parametrize(
    ("control", "changed"),
    [("[value='90']", {"rotation": 90}), ("[name=show_fps]", {"show_fps": True})],
)
def test_changed_while_the_page_reads_the_file(open_dialog, control, changed):
    editor = open_dialog()
    editor.page.evaluate(
        """([byHand, control]) => {
      const { get } = sidebox;
      sidebox.get = () => new Promise((done) => setTimeout(() => done(get()), 100));
      mac.state.layout = byHand;
      sidebox.onchange();
      preferences.querySelector(control).click();
    }""",
        [BY_HAND, control],
    )
    editor.page.wait_for_function("mac.saves.length")
    assert editor.saves == [BY_HAND | changed]  # neither of the two is lost
    editor.run("undo")
    assert editor.file == BY_HAND


def test_sidebox_helper(open_dialog):
    editor = open_dialog()
    expect(editor.preferences.get_by_text("Helper", exact=True)).to_be_hidden()
    editor.expect_status("Connected")


def test_dev_helper(open_dialog):
    checkout = "/Users/me/Sidebox worktrees/" + "a" * 70
    editor = open_dialog(helper={"kind": "dev", "checkout": checkout})
    editor.expect_status("Connected · Dev helper")
    expect(editor.preferences.get_by_text(checkout)).to_be_visible()
    editor.page.set_viewport_size(SMALLEST)
    button = editor.preferences.get_by_role("button", name="Use Sidebox\u2019s helper")
    button.scroll_into_view_if_needed()
    expect(button).to_be_in_viewport()
    editor.mac("mac.state.connected = false")
    editor.expect_status("Not connected · Dev helper")
    button.click()
    editor.expect_status("Not connected")
    expect(button).to_be_hidden()
    expect(editor.preferences).to_be_visible()
    assert editor.saves == []


def test_stopped_helper(open_dialog):
    editor = open_dialog(helper={"kind": "stopped"}, connected=False)
    editor.expect_status("Helper stopped (start from settings)")
    start = editor.preferences.get_by_role("button", name="Start")
    expect(start).to_be_visible()
    editor.mac("mac.state.connected = true")  # one in a terminal
    editor.expect_status("Connected")
    expect(start).to_be_hidden()
    editor.mac("mac.state.connected = false")
    start.click()
    editor.expect_status("Not connected")
    expect(start).to_be_hidden()
    assert editor.saves == []


def test_saving_takes_priority(open_dialog):
    editor = open_dialog(helper={"kind": "dev", "checkout": "/code"})
    editor.page.evaluate("mac.fail = 'disk full'")
    fps_counter(editor).click()
    editor.expect_status("Updating…")
    editor.expect_status("Not saved")
    editor.mac("mac.state.connected = false; mac.state.helper = { kind: 'stopped' }")
    expect(editor.preferences.get_by_role("button", name="Start")).to_be_visible()
    editor.expect_status("Not saved")


def test_firmware_on_connect_and_after_an_update(open_dialog):
    editor = open_dialog()
    row = editor.preferences.locator("#firmware")
    button = row.get_by_role("button", name="Update")
    expect(row).to_be_hidden()  # no reply yet, or Sidebox Dev
    editor.mac(f"mac.state.firmware = {{available: true, board: '{OLD}', app: '{APP}'}}")
    editor.expect_status("Connected · Firmware update available")
    expect(row).to_contain_text("Update available: 80653975481c → 5272226bc56b")
    expect(button).to_be_enabled()
    button.click()
    editor.expect_status("Sending firmware (42%)")
    expect(row).to_contain_text("Sending firmware (42%)")
    expect(button).to_be_disabled()
    expect(editor.preferences.locator("#helper")).to_be_hidden()
    editor.mac("mac.state.firmware = {progress: 'Checking firmware…'}")
    editor.expect_status("Checking firmware…")
    editor.mac(f"""
        mac.state.connected = true;
        mac.state.helper = {{kind: 'sidebox'}};
        mac.state.firmware = {{available: false, board: '{APP}', app: '{APP}'}};
    """)
    editor.expect_status("Connected")
    expect(row).to_contain_text("Up to date: 5272226bc56b")
    expect(row.get_by_role("button")).to_be_hidden()  # there's nothing to update
    editor.mac(f"mac.state.connected = false; mac.state.firmware = {{app: '{APP}'}}")
    expect(row).to_contain_text("Not connected")
    expect(row.get_by_role("button")).to_be_hidden()
    editor.mac("mac.state.connected = true")
    expect(row).to_contain_text("Unknown")
    assert editor.saves == []


def test_dev_helper_can_update_and_retry(open_dialog):
    editor = open_dialog(
        helper={"kind": "dev", "checkout": "/code"},
        firmware={"available": True, "app": APP},
    )
    expect(editor.preferences.locator("#firmware")).to_contain_text(
        "Update available: older firmware → 5272226bc56b"
    )
    editor.page.set_viewport_size(SMALLEST)
    editor.expect_status("Connected · Dev helper")
    button = editor.preferences.get_by_role("button", name="Update")
    button.scroll_into_view_if_needed()
    expect(button).to_be_in_viewport()
    # Both about the Mac's side, so in one box
    expect(editor.preferences.locator("#firmware + #helper")).to_be_visible()
    expect(editor.preferences.get_by_role("button", name="Done")).to_be_in_viewport()
    assert editor.preferences.bounding_box()["y"] > 52
    button.click()
    editor.expect_status("Sending firmware (42%)")
    editor.mac(f"""
        mac.state.connected = true;
        mac.state.helper = {{kind: 'dev', checkout: '/code'}};
        mac.state.firmware = {{available: true, app: '{APP}'}};
    """)
    editor.expect_status("Connected · Dev helper")
    expect(button).to_be_enabled()
    button.click()
    editor.expect_status("Sending firmware (42%)")
