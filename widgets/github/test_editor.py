"""What the GitHub button shows with its settings, i.e. the `stateOf()` in its design."""

import re

from editor import GITHUB_NAME, badges, with_settings
from playwright.sync_api import expect

from widgets.github.provider import COLORS, DEFAULTS, SHOWS


def test_what_the_badges_count(open_editor):
    editor = open_editor()
    assert badges(editor) == ["2", "6"]
    editor.click(GITHUB_NAME)
    top, bottom = editor.settings.get_by_role("combobox", name="Show").all()
    for menu in (top, bottom):
        expect(menu.locator("option")).to_have_text(["All", "Unread", "Read", "Off"])
    top.select_option("All")
    assert badges(editor) == ["8", "6"]
    bottom.select_option("Unread")
    assert badges(editor) == ["8", "2"]
    assert editor.file == with_settings(top_shows="all", bottom_shows="unread")
    top.select_option("Read")
    assert badges(editor) == ["6", "2"]
    top.select_option("Off")
    assert badges(editor) == ["2"]
    top.select_option("Unread")  # the default
    assert editor.file == with_settings(bottom_shows="unread")


def test_count_that_there_isnt(open_editor):
    """Set by hand. It's the default one, like on the board."""
    editor = open_editor(with_settings(top_shows="done"))
    assert badges(editor) == ["2", "6"]


def test_colors_of_the_badges(open_editor):
    editor = open_editor()
    top, bottom = editor.page.locator(".place .github .badge").all()
    editor.click(GITHUB_NAME)
    for badge, corner in ((top, "Top right"), (bottom, "Bottom right")):
        for name in COLORS:
            color = editor.color(corner, name.capitalize())
            color.click()
            shown = color.evaluate("(dot) => getComputedStyle(dot).backgroundColor")
            assert re.fullmatch(r"rgb\(.+\)", shown)
            expect(badge).to_have_css("background-color", shown)


def test_no_color_for_a_badge_thats_off(open_editor):
    """It's grayed out, but not forgotten."""
    editor = open_editor(with_settings(top_color="blue"))
    editor.click(GITHUB_NAME)
    top = editor.settings.get_by_role("combobox", name="Show").first
    blue = editor.color("Top right", "Blue")
    top.select_option("Off")
    expect(blue).to_be_disabled()
    expect(blue).to_be_checked()
    expect(editor.color("Bottom right", "Yellow")).to_be_enabled()
    top.select_option("All")
    expect(blue).to_be_enabled()
    assert editor.file == with_settings(top_color="blue", top_shows="all")


def test_same_options_as_in_the_helper(open_editor):
    editor = open_editor()
    editor.click(GITHUB_NAME)
    for name in ("top_shows", "bottom_shows"):
        menu = editor.settings.locator(f"[name={name}]")
        values = menu.locator("option").evaluate_all("(all) => all.map(({ value }) => value)")
        assert values == [*SHOWS]
        expect(menu).to_have_value(DEFAULTS[name])
    colors = editor.settings.get_by_role("radio")
    assert [each.input_value() for each in colors.all()] == [*COLORS, *COLORS]
    checked = editor.settings.get_by_role("radio", checked=True)
    assert [each.input_value() for each in checked.all()] == [
        DEFAULTS["top_color"],
        DEFAULTS["bottom_color"],
    ]
