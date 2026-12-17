"""What each widget shows with its settings, i.e. the `stateOf()` in its design.

A new widget with settings adds its test here.
"""

import re

from editor import (
    ANY,
    BAKERY,
    CLUB,
    GITHUB_NAME,
    SLACK_NAME,
    Editor,
    badges,
    choices,
    choose,
    click_at,
    on_button,
    only,
    picture,
    slack,
    with_settings,
)
from playwright.sync_api import expect


def test_github_badges(open_editor):
    editor = open_editor()
    assert badges(editor) == ["2", "6"]
    editor.click(GITHUB_NAME)
    unread, read = editor.switch("Unread"), editor.switch("Read, but not done")
    expect(unread).to_be_checked()
    read.click()
    expect(read).not_to_be_checked()
    assert badges(editor) == ["2"]
    assert editor.saves == [with_settings(show_read=False)]
    unread.click()
    assert badges(editor) == []
    assert editor.file == with_settings(show_read=False, show_unread=False)
    read.click()
    assert badges(editor) == ["6"]
    editor.run("undo")
    expect(read).not_to_be_checked()  # still selected
    assert badges(editor) == []
    assert editor.file == with_settings(show_read=False, show_unread=False)


CLAUDE_NAME = "Claude usage"


def usage(editor: Editor) -> list[str]:
    return editor.page.locator(".place .claude .usage-value").all_text_contents()


def test_claude_usage_left_or_used(open_editor):
    """The only switch that's off by default."""
    editor = open_editor()
    left, used = ["58%", "39%", "72%"], ["42%", "61%", "28%"]
    assert usage(editor) == left
    editor.click(CLAUDE_NAME)
    switch = editor.switch("Show usage consumed")
    expect(switch).to_have_accessible_description(re.compile("^Fill usage limit bars from 0%"))
    expect(switch).not_to_be_checked()
    switch.click()
    expect(switch).to_be_checked()
    assert usage(editor) == used
    claude = next(w for w in editor.file["widgets"] if w["type"] == "claude")
    assert claude["settings"] == {"show_used": True}
    switch.click()
    expect(switch).not_to_be_checked()
    assert usage(editor) == left
    claude = next(w for w in editor.file["widgets"] if w["type"] == "claude")
    assert claude["settings"] == {"show_used": False}


def test_icon_of_the_workspace(open_editor):
    robot, bread = {"icon": "data:,robot"}, {"icon": "data:,bread"}
    editor = open_editor(only(slack()), choices=choices(CLUB | robot, BAKERY | bread))
    icon = on_button(editor)
    editor.click(SLACK_NAME)
    expect(icon).to_be_hidden()
    editor.menu.select_option("Robot Club")
    expect(icon).to_have_css("background-image", 'url("data:,robot")')
    choose(editor, "Choose image…", picture(editor, 10, 10))
    expect(icon).to_have_css("background-image", re.compile("data:image/png"))
    editor.button("Remove image").click()
    expect(icon).to_have_css("background-image", 'url("data:,robot")')
    editor.menu.select_option(ANY)
    expect(icon).to_be_hidden()


def test_slack_badge(open_editor):
    """With a workspace it's only the one from there, so it's another number."""
    layout = only(slack(), slack(name="slack-2", x=24, settings={"workspace": "T1"}))
    editor = open_editor(layout, choices=choices(CLUB, BAKERY))
    badges = editor.page.locator(".place .slack .badge")
    expect(badges).to_have_text(["5", "2"])
    click_at(editor, slack())
    editor.menu.select_option("Robot Club")
    expect(badges).to_have_text(["2", "2"])
    editor.menu.select_option(ANY)
    expect(badges).to_have_text(["5", "2"])
