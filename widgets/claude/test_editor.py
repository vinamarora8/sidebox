"""What the Claude widget shows with its settings, i.e. the `stateOf()` in its design."""

import re

from editor import Editor
from playwright.sync_api import expect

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
