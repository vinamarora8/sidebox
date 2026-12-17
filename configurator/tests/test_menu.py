"""A setting with a menu, where only the Mac knows what can be chosen.

That's the workspace of a Slack button. A menu with its options from the design is in
widgets/github/test_editor.py.
"""

import json
import re

import pytest
from editor import ANY, BAKERY, CLUB, SLACK_NAME, choices, click_at, on_button, only, slack
from playwright.sync_api import expect


def test_choose_a_workspace(open_editor):
    editor = open_editor(only(slack()), choices=choices(CLUB, BAKERY))
    editor.click(SLACK_NAME)
    assert editor.offered() == [ANY, "Robot Club", "Night  Bakery"]
    expect(editor.menu).to_have_value("")
    expect(editor.menu).to_have_accessible_description(re.compile("Choose one to count only its"))
    editor.menu.select_option("Robot Club")
    assert editor.file == only(slack(settings={"workspace": "T2"}))
    editor.menu.select_option("T1")
    assert editor.file == only(slack(settings={"workspace": "T1"}))
    editor.run("undo")
    expect(editor.menu).to_have_value("T2")
    assert editor.file == only(slack(settings={"workspace": "T2"}))
    editor.menu.select_option(ANY)
    assert editor.file == only(slack(settings={}))
    editor.run("undo")
    editor.run("undo")
    assert editor.file == only(slack())
    expect(editor.menu).to_have_value("")


def test_each_slack_button_has_its_own_workspace(open_editor):
    first = slack(settings={"workspace": "T1", "by_hand": 1})
    second = slack(name="slack-2", x=24)
    editor = open_editor(only(first, second), choices=choices(CLUB, BAKERY))
    click_at(editor, second)
    expect(editor.menu).to_have_value("")
    editor.menu.select_option("Robot Club")
    changed = second | {"settings": {"workspace": "T2"}}
    assert editor.file == only(first, changed)
    click_at(editor, first)
    expect(editor.menu).to_have_value("T1")
    editor.menu.select_option(ANY)
    assert editor.file == only(first | {"settings": {"by_hand": 1}}, changed)


def test_icon_that_arrives_later(open_editor):
    """The helper has to download it first. The menu may be open by then, so it's left alone."""
    editor = open_editor(only(slack(settings={"workspace": "T2"})), choices=choices(CLUB))
    expect(on_button(editor)).to_be_hidden()
    editor.click(SLACK_NAME)
    option = editor.menu.locator("option").nth(1).element_handle()
    later = choices(CLUB | {"icon": "data:,robot"})
    editor.mac(f"mac.state.choices = {json.dumps(later)}")
    expect(on_button(editor)).to_be_visible()
    assert option.evaluate("(option) => option.isConnected")


def test_workspace_from_the_keyboard(open_editor):
    editor = open_editor(only(slack()), choices=choices(CLUB, BAKERY))
    editor.place(SLACK_NAME).focus()
    editor.page.keyboard.press("Enter")
    expect(editor.menu).to_be_focused()
    editor.page.keyboard.type("Robot")
    assert editor.file == only(slack(settings={"workspace": "T2"}))
    expect(editor.menu).to_be_focused()
    editor.page.keyboard.press("Tab")
    expect(editor.button("Choose…")).to_be_focused()
    editor.page.keyboard.press("Shift+Tab")
    expect(editor.menu).to_be_focused()
    editor.page.keyboard.press("Escape")
    expect(editor.place(SLACK_NAME)).to_be_focused()


@pytest.mark.parametrize("offered", [{}, choices(), choices(CLUB)])
def test_workspace_that_isnt_offered(open_editor, offered):
    """Set by hand, or Slack's file can't be read. It's still what the button opens."""
    layout = only(slack(settings={"workspace": "T0123ABCD"}))
    editor = open_editor(layout, choices=offered)
    editor.click(SLACK_NAME)
    expect(editor.menu).to_have_value("T0123ABCD")
    assert editor.offered()[-1] == "T0123ABCD"
    assert editor.saves == []
    editor.menu.select_option(ANY)
    editor.run("undo")
    expect(editor.menu).to_have_value("T0123ABCD")
    assert editor.file == layout


def test_workspaces_that_change(open_editor):
    editor = open_editor(only(slack(settings={"workspace": "T1"})), choices=choices(CLUB))
    editor.click(SLACK_NAME)
    editor.menu.focus()
    assert editor.offered() == [ANY, "Robot Club", "T1"]
    editor.mac(f"mac.state.choices = {json.dumps(choices(CLUB, BAKERY))}")
    assert editor.offered() == [ANY, "Robot Club", "Night  Bakery"]
    expect(editor.menu).to_have_value("T1")
    expect(editor.menu).to_be_focused()
    assert editor.saves == []


def test_open_menu_is_left_alone(open_editor):
    """Nothing in it changed, so its options have to stay the same ones."""
    editor = open_editor(only(slack()), choices=choices(CLUB, BAKERY))
    editor.click(SLACK_NAME)
    option = editor.menu.locator("option").last.element_handle()
    editor.mac("mac.state.connected = false")
    editor.expect_status("Not connected")
    assert option.evaluate("(option) => option.isConnected")


def test_no_menu_while_the_file_has_a_mistake(open_editor):
    editor = open_editor(only(slack()), choices=choices(CLUB))
    editor.click(SLACK_NAME)
    editor.mac("mac.state.error = 'not valid JSON'")
    expect(editor.menu).to_be_disabled()
    expect(editor.button("Choose…")).to_be_disabled()
    editor.mac("delete mac.state.error")
    expect(editor.menu).to_be_enabled()
