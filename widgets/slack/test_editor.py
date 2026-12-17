"""What the Slack button shows with its settings, i.e. the `stateOf()` in its design."""

import re

from editor import (
    ANY,
    BAKERY,
    CLUB,
    SLACK_NAME,
    choices,
    choose,
    click_at,
    on_button,
    only,
    picture,
    slack,
)
from playwright.sync_api import expect


def test_icon_of_the_workspace(open_editor):
    robot, bread = {"icon": "data:,robot"}, {"icon": "data:,bread"}
    editor = open_editor(only(slack()), choices=choices(CLUB | robot, BAKERY | bread))
    icon = on_button(editor)
    editor.click(SLACK_NAME)
    expect(icon).to_be_hidden()
    editor.menu.select_option("Robot Club")
    expect(icon).to_have_css("background-image", 'url("data:,robot")')
    choose(editor, "Choose…", picture(editor, 10, 10))
    expect(icon).to_have_css("background-image", re.compile("data:image/png"))
    editor.button("Remove").click()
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
