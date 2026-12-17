"""The layout and its file: undo and Reset, what's kept, failed saves, changes from outside."""

import json

from editor import BY_HAND, MIC_NAME, SETTLE_MS, SWAPPED, with_settings, without
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect

# --- Undo and Reset -----------------------------------------------------------------------------


def test_undo(open_editor):
    editor = open_editor()
    editor.drop(MIC_NAME, 590, 570)
    editor.drop("Player", 164, 24)
    first, second = editor.saves
    assert first != second
    editor.run("undo")
    assert editor.file == first
    editor.run("undo")
    assert editor.file == DEFAULT_LAYOUT
    editor.run("undo")  # nothing left
    assert len(editor.saves) == 4


def test_undo_waits_for_the_end_of_a_drag(open_editor):
    editor = open_editor()
    editor.drop(MIC_NAME, 590, 570)
    editor.drag("Player", 164, 24)
    editor.run("undo")
    editor.page.mouse.up()
    assert len(editor.saves) == 2
    assert editor.saves[1] != DEFAULT_LAYOUT


def test_hidden_widget_stays_hidden_until_reset(open_editor):
    layout = without(DEFAULT_LAYOUT, ("clock", None))
    editor = open_editor(layout)
    assert "Clock" not in editor.shown()
    editor.drop(MIC_NAME, 590, 570)
    assert len(editor.file["widgets"]) == len(layout["widgets"])
    editor.run("reset")
    assert editor.file == DEFAULT_LAYOUT
    assert editor.shown()["Clock"] == [164, 24]
    assert "reset" not in editor.commands


def test_rotate(open_editor):
    editor = open_editor()
    before = editor.shown()
    for _ in range(4):
        editor.run("rotateClockwise")
    assert editor.saves == [DEFAULT_LAYOUT | {"rotation": r} for r in (90, 180, 270, 0)]
    expect(editor.message).to_have_text("Not turned anymore. The sidebox restarts to show it.")
    editor.run("undo")
    assert editor.file["rotation"] == 270
    editor.run("rotateCounterclockwise")
    assert editor.file["rotation"] == 180
    editor.run("rotateCounterclockwise")
    expect(editor.message).to_have_text("Turned by 90°. The sidebox restarts to show it.")
    editor.run("rotateCounterclockwise")
    editor.run("rotateCounterclockwise")
    assert editor.file["rotation"] == 270
    assert editor.shown() == before  # here, everything stays upright


def test_reset_and_moving_keep_the_rotation(open_editor):
    editor = open_editor(DEFAULT_LAYOUT | {"rotation": 90})
    assert "reset" not in editor.commands
    editor.drop(MIC_NAME, 590, 570)
    assert editor.file == SWAPPED | {"rotation": 90}
    editor.run("reset")
    assert editor.file == DEFAULT_LAYOUT | {"rotation": 90}


# --- What's in the file -------------------------------------------------------------------------


def test_layout_off_the_grid_is_shown_as_it_is(open_editor):
    editor = open_editor(BY_HAND)
    assert list(editor.shown().values()) == [[w["x"], w["y"]] for w in BY_HAND["widgets"]]
    editor.press("Clock")  # only a click
    editor.page.mouse.up()
    editor.page.wait_for_timeout(SETTLE_MS)
    assert editor.saves == []


def test_moving_puts_everything_on_the_grid_and_loses_nothing(open_editor):
    editor = open_editor(BY_HAND)
    editor.drop("Clock", 24, 500)
    file = editor.file
    assert all((w["x"] - 24) % 70 == 0 and (w["y"] - 24) % 70 == 0 for w in file["widgets"])

    def without_positions(layout: dict) -> dict:
        return layout | {"widgets": [w | {"x": 0, "y": 0} for w in layout["widgets"]]}

    assert without_positions(file) == without_positions(BY_HAND)
    editor.run("undo")
    assert editor.file == BY_HAND


def test_unknown_widgets_are_boxes_with_their_name(open_editor):
    editor = open_editor(BY_HAND)
    names = ["made-up", "macro coffee", "constructor"]
    assert editor.page.locator(".unknown").all_text_contents() == names


def test_reset_keeps_fields_it_doesnt_know(open_editor):
    editor = open_editor(BY_HAND)
    editor.run("reset")
    file = editor.file
    assert file["comment"] == "mine"
    github = next(w for w in with_settings(new=[1])["widgets"] if w["type"] == "github")
    assert github in file["widgets"]


# --- Saving that fails --------------------------------------------------------------------------


def test_failed_save_is_visible_and_loses_nothing(open_editor):
    editor = open_editor()
    editor.page.evaluate("mac.fail = 'the disk is full'")
    editor.drop(MIC_NAME, 590, 570)
    expect(editor.message).to_contain_text("the disk is full")
    editor.expect_status("Not saved")
    assert editor.shown()[MIC_NAME] == [584, 584]

    # Plugging it out and in has nothing to do with the file, so the change has to survive that
    editor.mac("mac.state.connected = false")
    editor.mac("mac.state.connected = true")
    assert editor.shown()[MIC_NAME] == [584, 584]
    expect(editor.message).to_contain_text("the disk is full")

    editor.page.evaluate("mac.fail = null")
    editor.page.get_by_role("button", name="Try again").click()
    assert editor.file == SWAPPED
    editor.expect_status("Connected")
    expect(editor.page.locator("#retry")).to_be_hidden()


def test_next_move_after_a_failed_save_saves_both(open_editor):
    editor = open_editor()
    editor.page.evaluate("mac.fail = 'the disk is full'")
    editor.drop(MIC_NAME, 590, 570)
    editor.expect_status("Not saved")
    editor.page.evaluate("mac.fail = null")
    editor.drop("Player", 164, 24)
    file = editor.file
    assert [(w["x"], w["y"]) for w in file["widgets"] if w.get("id") == "mic"] == [(584, 584)]
    assert [(w["x"], w["y"]) for w in file["widgets"] if w["type"] == "player"] == [(164, 24)]
    editor.expect_status("Connected")


def test_moving_on_while_a_save_takes_long(open_editor):
    editor = open_editor()
    editor.page.evaluate("void (mac.hold = new Promise((done) => { mac.release = done; }))")
    editor.drop(MIC_NAME, 590, 570)
    editor.drop("Player", 164, 24)
    editor.mac("")  # answers may not be older than what's on the page
    assert editor.shown()["Player"] == [164, 24]
    editor.page.evaluate("mac.release()")
    assert editor.shown()["Player"] == [164, 24]
    assert editor.file["widgets"] == editor.saves[-1]["widgets"]
    assert [(w["x"], w["y"]) for w in editor.file["widgets"] if w["type"] == "player"] == [
        (164, 24)
    ]
    assert "undo" in editor.commands


# --- Changes from outside -----------------------------------------------------------------------


def test_connection(open_editor):
    editor = open_editor(connected=False)
    editor.expect_status("Not connected")
    editor.drop(MIC_NAME, 590, 570)
    assert editor.saves == [SWAPPED]
    editor.mac("mac.state.connected = true")
    editor.expect_status("Connected")
    assert "undo" in editor.commands


def test_file_edited_by_hand(open_editor):
    editor = open_editor()
    editor.drop(MIC_NAME, 590, 570)
    editor.mac(f"mac.state.layout = {json.dumps(BY_HAND)}")
    assert editor.shown()["Clock"] == [5, 7]
    editor.run("undo")  # would throw away what was done by hand
    assert editor.file == BY_HAND


def test_file_edited_during_a_drag(open_editor):
    editor = open_editor()
    editor.drag("Clock", 300, 300)
    editor.mac("")  # nothing changed: the drag goes on
    expect(editor.page.locator(".held")).to_have_count(1)
    editor.mac(f"mac.state.layout = {json.dumps(BY_HAND)}")
    expect(editor.page.locator(".held")).to_have_count(0)
    editor.page.mouse.up()
    assert editor.shown()["Clock"] == [5, 7]
    assert editor.saves == []


def test_file_edited_while_something_isnt_saved(open_editor):
    editor = open_editor()
    editor.page.evaluate("mac.fail = 'the disk is full'")
    editor.drop(MIC_NAME, 590, 570)
    editor.expect_status("Not saved")
    editor.mac(f"mac.fail = null; mac.state.layout = {json.dumps(BY_HAND)}")
    assert editor.shown()["Clock"] == [5, 7]
    editor.run("undo")  # what I did is still there
    assert editor.file == SWAPPED


def test_rotated_while_the_page_reads_the_file(open_editor):
    editor = open_editor()
    editor.page.evaluate(
        """(byHand) => {
      const { get } = sidebox;
      sidebox.get = () => new Promise((done) => setTimeout(() => done(get()), 100));
      mac.state.layout = byHand;
      sidebox.onchange();
      sidebox.oncommand('rotateClockwise');
    }""",
        BY_HAND,
    )
    editor.page.wait_for_function("mac.saves.length")
    assert editor.saves == [BY_HAND | {"rotation": 90}]  # neither of the two is lost
    editor.run("undo")
    assert editor.file == BY_HAND


def test_mistake_in_the_file(open_editor):
    """Moving something would overwrite what's being edited by hand, so only Reset does that."""
    editor = open_editor()
    before = editor.shown()
    editor.mac("mac.state.error = 'clock and mute overlap'")
    expect(editor.message).to_contain_text("clock and mute overlap")
    editor.drop(MIC_NAME, 590, 570)
    editor.place(MIC_NAME).focus()
    editor.page.keyboard.press("ArrowRight")
    assert editor.commands == ["reset"]
    for command in ("rotateCounterclockwise", "rotateClockwise"):
        editor.run(command)  # clicked just before the mistake was found
    assert editor.shown() == before
    assert editor.saves == []
    editor.mac(f"delete mac.state.error; mac.state.layout = {json.dumps(SWAPPED)}")
    assert editor.shown()[MIC_NAME] == [584, 584]
    expect(editor.message).not_to_contain_text("overlap")


def test_mistake_in_the_file_that_was_taken_back(open_editor):
    editor = open_editor()
    editor.drop(MIC_NAME, 590, 570)
    editor.mac("mac.state.error = 'not valid JSON'")
    assert "undo" not in editor.commands
    editor.mac("delete mac.state.error")
    editor.run("undo")
    assert editor.file == DEFAULT_LAYOUT


def test_mistake_in_the_file_right_from_the_start(open_editor):
    editor = open_editor(error="not valid JSON", layout=None)
    assert editor.shown() == {}
    expect(editor.message).to_contain_text("not valid JSON")
    editor.run("reset")
    assert editor.file == DEFAULT_LAYOUT
    editor.expect_status("Connected")
    expect(editor.message).not_to_contain_text("not valid JSON")
