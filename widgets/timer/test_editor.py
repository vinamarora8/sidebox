"""The focus timer's length, with the ones that the helper offers."""

from editor import only
from playwright.sync_api import expect

from widgets.timer.provider import Timer

TIMER = {"type": "timer", "x": 24, "y": 24, "w": 112, "h": 112}


def test_length_of_the_timer(open_editor):
    editor = open_editor(only(TIMER), choices=Timer().choices)
    editor.click("Focus timer")
    length = editor.settings.get_by_role("combobox", name="Length")
    expect(length.locator("option")).to_have_text(
        ["25 minutes", "5 minutes", "15 minutes", "45 minutes", "60 minutes"]
    )
    length.select_option("45 minutes")
    assert editor.file == only(TIMER | {"settings": {"minutes": "45"}})
    length.select_option("25 minutes")
    assert "minutes" not in editor.file["widgets"][0].get("settings", {})
