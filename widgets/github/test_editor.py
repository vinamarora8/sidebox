"""What the GitHub button shows with its settings, i.e. the `stateOf()` in its design."""

from editor import GITHUB_NAME, badges, with_settings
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
