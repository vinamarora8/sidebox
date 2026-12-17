"""Moving the widgets on the screen, with the mouse and from the keyboard."""

import pytest
from editor import GITHUB_NAME, MIC, MIC_NAME, SETTLE_MS, SMALLEST, SWAPPED, without
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import expect

# --- Dragging -----------------------------------------------------------------------------------


def test_drag_moves_the_others_and_saves(open_editor):
    editor = open_editor()
    editor.drag(MIC_NAME, 590, 570)
    expect(editor.page.locator("#slot")).to_have_class("slot on")
    editor.page.wait_for_timeout(SETTLE_MS)
    assert editor.shown()[GITHUB_NAME] == [164, 584]  # already out of the way
    assert editor.saves == []  # but not before it's dropped
    editor.page.mouse.up()
    assert editor.saves == [SWAPPED]
    expect(editor.page.locator("#slot")).to_have_class("slot")
    editor.expect_status("Updating…")
    editor.expect_status("Connected")


def test_letting_go_very_quickly(open_editor):
    """Faster than the others would move out of the way, with a single move in between."""
    editor = open_editor()
    editor.drop(MIC_NAME, 590, 570, steps=1)
    assert editor.saves == [SWAPPED]


# Above it, below it, on the settings, and off the window
@pytest.mark.parametrize("at", [(300, -60), (300, 760), (900, 300), (10_000, 10_000)])
def test_dropped_off_the_screen(open_editor, at):
    """Wherever that is, the widget is gone."""
    editor = open_editor()
    before = editor.shown()
    editor.drag(MIC_NAME, 590, 570)
    editor.page.wait_for_timeout(SETTLE_MS)
    editor.page.mouse.move(*editor.point(*at), steps=3)
    expect(editor.message).to_contain_text("Let go to take it off the screen")
    expect(editor.row(MIC_NAME)).to_have_class("row target")
    others = {name: at for name, at in before.items() if name != MIC_NAME}
    assert {name: at for name, at in editor.shown().items() if name != MIC_NAME} == others
    assert editor.saves == []
    editor.page.mouse.up()
    assert editor.shown() == others
    assert editor.file == without(DEFAULT_LAYOUT, MIC)
    expect(editor.message).not_to_contain_text("Let go")
    editor.run("undo")
    assert editor.file == DEFAULT_LAYOUT


def test_quickly_dropped_off_the_screen(open_editor):
    editor = open_editor()
    editor.drop(MIC_NAME, 300, -200, steps=1)
    assert editor.file == without(DEFAULT_LAYOUT, MIC)


def test_dropped_just_off_the_edge(open_editor):
    """That's still meant for the screen."""
    editor = open_editor()
    editor.press(MIC_NAME)
    editor.page.mouse.move(*editor.point(640, 735), steps=5)
    editor.page.mouse.up()
    assert editor.saves == [SWAPPED]


def test_escape_off_the_screen(open_editor):
    editor = open_editor()
    before = editor.shown()
    editor.drag(MIC_NAME, 900, 300)
    expect(editor.message).to_contain_text("Let go")
    editor.page.keyboard.press("Escape")
    editor.page.mouse.up()
    assert editor.shown() == before
    assert editor.saves == []


def test_escape_cancels_a_drag(open_editor):
    editor = open_editor()
    before = editor.shown()
    editor.drag(MIC_NAME, 590, 570)
    editor.page.wait_for_timeout(SETTLE_MS)
    editor.page.keyboard.press("Escape")
    assert editor.shown() == before
    editor.page.mouse.move(*editor.point(300, 300))  # the button is still down
    editor.page.mouse.up()
    editor.page.wait_for_timeout(SETTLE_MS)
    assert editor.shown() == before
    assert editor.saves == []
    editor.drop(MIC_NAME, 590, 570)  # and the next one works
    assert editor.saves == [SWAPPED]


@pytest.mark.parametrize("event", ["pointercancel", "lostpointercapture"])
def test_cancelled_drag(open_editor, event):
    editor = open_editor()
    before = editor.shown()
    editor.drag(MIC_NAME, 590, 570)
    # The only one that isn't real input: a mouse can't cancel
    editor.page.evaluate(
        """(type) => document.querySelector('.held').dispatchEvent(
             new PointerEvent(type, { bubbles: true, pointerId: drag.pointer }))""",
        event,
    )
    editor.page.mouse.up()
    editor.page.wait_for_timeout(SETTLE_MS)
    assert editor.shown() == before
    assert editor.saves == []


def test_release_that_got_lost(open_editor):
    """The next press starts over, instead of being stuck with the widget from before."""
    editor = open_editor()
    editor.drag(GITHUB_NAME, 300, 300)
    editor.page.evaluate(
        """(label) => document.querySelector(`.place[aria-label^="${label}"]`).dispatchEvent(
             new PointerEvent('pointerdown', { bubbles: true, pointerId: drag.pointer }))""",
        MIC_NAME,
    )
    expect(editor.page.locator(".held")).to_have_count(0)
    editor.page.mouse.up()
    assert editor.saves == []


def test_other_buttons_dont_drag(open_editor):
    editor = open_editor()
    editor.page.mouse.move(*editor.point(194, 614))
    editor.page.mouse.down(button="right")
    editor.page.mouse.move(*editor.point(620, 614), steps=5)
    editor.page.mouse.up(button="right")
    assert editor.saves == []


def test_no_room(open_editor):
    """The player is so wide that the rail only fits left or right of it, not in the middle."""
    editor = open_editor()
    before = editor.shown()
    editor.drop("Volume rail", 304, 24)
    expect(editor.message).to_contain_text("no room for it here")
    assert editor.shown() == before
    assert editor.saves == []


def test_smaller_window(open_editor):
    editor = open_editor()
    before = editor.page.evaluate("board.style.transform")
    editor.page.set_viewport_size(SMALLEST)
    editor.page.wait_for_function("(before) => board.style.transform !== before", arg=before)
    editor.drop(MIC_NAME, 590, 570)
    assert editor.saves == [SWAPPED]


# --- Keyboard -----------------------------------------------------------------------------------


def test_arrow_keys(open_editor):
    editor = open_editor()
    editor.place(MIC_NAME).focus()
    editor.page.keyboard.press("ArrowRight")
    assert editor.shown()[MIC_NAME] == [304, 584]
    expect(editor.page.locator("#spoken")).to_have_text(f"{MIC_NAME}: column 5, row 9")
    editor.page.keyboard.press("ArrowLeft")
    editor.page.keyboard.press("ArrowUp")
    assert editor.shown()[MIC_NAME][1] < 584
    assert len(editor.saves) == 3
    expect(editor.place(MIC_NAME)).to_be_focused()


def test_arrow_key_with_no_room(open_editor):
    editor = open_editor()
    editor.place("Volume rail").focus()
    editor.page.keyboard.press("ArrowLeft")
    expect(editor.message).to_contain_text("no room for it that way")
    assert editor.saves == []


def test_clicked_widget_moves_with_the_arrow_keys(open_editor):
    editor = open_editor()
    editor.press(MIC_NAME)
    editor.page.mouse.up()
    editor.page.keyboard.press("ArrowRight")
    assert editor.shown()[MIC_NAME] == [304, 584]


def test_everything_can_be_reached_with_tab(open_editor):
    """And it's visible where the focus is. WebKit skips buttons by default."""
    editor = open_editor(SWAPPED)
    seen = []
    names = editor.rows()
    for _ in range(len(names) + len(DEFAULT_LAYOUT["widgets"])):
        editor.page.keyboard.press("Tab")
        seen.append(
            editor.page.evaluate("""() => {
              const element = document.activeElement;
              const { outlineStyle } = getComputedStyle(element);
              const ring = getComputedStyle(element, '::after').borderTopColor;
              const visible = outlineStyle !== 'none' || ring === 'rgb(61, 155, 255)';
              return [element.ariaLabel.split(/[:.]/)[0], visible];
            }""")
        )
    assert seen == [[name, True] for name in [*names, *editor.shown()]]
