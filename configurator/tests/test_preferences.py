"""The dialog with the settings of the sidebox itself: opening it, the rotation, the FPS counter."""

import json

import pytest
from editor import BY_HAND, GITHUB_NAME, MIC_NAME, SMALLEST, SWAPPED, Editor
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect

CLOCKWISE, COUNTERCLOCKWISE = "Rotate Clockwise", "Rotate Counterclockwise"


@pytest.fixture
def open_dialog(open_editor):
    """The editor, with the dialog in front."""

    def open_it(*args, **state) -> Editor:
        editor = open_editor(*args, **state)
        editor.settle()
        editor.run("preferences")
        expect(editor.preferences).to_be_visible()
        return editor

    return open_it


def rotate(editor: Editor, label: str) -> None:
    editor.preferences.get_by_role("button", name=label).click()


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
    editor = open_dialog()
    editor.page.set_viewport_size(SMALLEST)
    box = editor.preferences.bounding_box()
    assert box["y"] > 52  # the title bar
    assert box["y"] + box["height"] < SMALLEST["height"]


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
    for _ in range(3):
        editor.page.keyboard.press("Shift+Tab")
        editor.page.keyboard.press("Space")
    assert editor.file == DEFAULT_LAYOUT | {"show_fps": True, "rotation": 0}
    assert [save.get("rotation") for save in editor.saves] == [None, 90, 0]


# --- The settings -------------------------------------------------------------------------------


def test_rotate(open_dialog):
    editor = open_dialog()
    before = editor.shown()
    shown = editor.preferences.get_by_role("status")
    expect(shown).to_have_text("0°")
    for _ in range(4):
        rotate(editor, CLOCKWISE)
    assert editor.saves == [DEFAULT_LAYOUT | {"rotation": r} for r in (90, 180, 270, 0)]
    editor.run("undo")
    expect(shown).to_have_text("270°")
    rotate(editor, COUNTERCLOCKWISE)
    assert editor.file["rotation"] == 180
    for _ in range(3):
        rotate(editor, COUNTERCLOCKWISE)
    assert editor.file["rotation"] == 270
    assert editor.shown() == before  # here, everything stays upright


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


def test_the_file_changes_while_it_is_open(open_dialog):
    editor = open_dialog()
    editor.mac(f"mac.state.layout = {json.dumps(BY_HAND | {'rotation': 180, 'show_fps': True})}")
    expect(editor.preferences.get_by_role("status")).to_have_text("180°")
    expect(fps_counter(editor)).to_be_checked()
    editor.mac("mac.state.error = 'not valid JSON'")  # a change would overwrite what's in there
    expect(fps_counter(editor)).to_be_disabled()
    for label in (CLOCKWISE, COUNTERCLOCKWISE):
        expect(editor.preferences.get_by_role("button", name=label)).to_be_disabled()
    expect(editor.preferences.get_by_role("button", name="Done")).to_be_enabled()


@pytest.mark.parametrize(
    ("control", "changed"),
    [(f"[title='{CLOCKWISE}']", {"rotation": 90}), ("[name=show_fps]", {"show_fps": True})],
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
