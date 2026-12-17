"""A setting that's an image of one's own: choosing, changing and removing it.

Only the Slack button has one, for its icon.
"""

import base64
import json
import re
import struct

from editor import (
    CLUB,
    SLACK_NAME,
    Editor,
    choices,
    choose,
    click_at,
    on_button,
    only,
    picture,
    slack,
)
from playwright.sync_api import expect


def size_of_saved(editor: Editor, name: str) -> tuple[int, int]:
    """From the PNG's header."""
    png = base64.b64decode(editor.page.evaluate(f"mac.images['{name}']"))
    return struct.unpack(">II", png[16:24])


def test_choose_an_image(open_editor):
    editor = open_editor(only(slack(settings={"workspace": "T2"})), choices=choices(CLUB))
    editor.click(SLACK_NAME)
    expect(on_button(editor)).to_be_hidden()
    expect(editor.button("Remove image")).to_be_hidden()
    choose(editor, "Choose image…", picture(editor, 1000, 500))
    expect(on_button(editor)).to_be_visible()
    assert editor.file == only(slack(settings={"workspace": "T2", "image": "1.png"}))
    assert size_of_saved(editor, "1.png") == (256, 128)
    choose(editor, "Change image…", picture(editor, 40, 30))
    expect(on_button(editor)).to_have_css("background-image", re.compile("data:image/png"))
    assert editor.file == only(slack(settings={"workspace": "T2", "image": "2.png"}))
    assert size_of_saved(editor, "2.png") == (256, 192)
    editor.run("undo")
    assert editor.file == only(slack(settings={"workspace": "T2", "image": "1.png"}))
    editor.button("Remove image").click()
    expect(on_button(editor)).to_be_hidden()
    expect(editor.button("Choose image…")).to_be_focused()
    assert editor.file == only(slack(settings={"workspace": "T2"}))


def test_image_from_before(open_editor):
    """One that's in the layout already, and one that the Mac doesn't have."""
    there = slack(settings={"image": "cat.png"})
    missing = slack(name="slack-2", x=24, settings={"image": "dog.png"})
    editor = open_editor(only())
    editor.mac(f"""
        mac.images['cat.png'] = '{base64.b64encode(picture(editor, 10, 10)).decode()}';
        mac.state.layout = {json.dumps(only(there, missing))}""")
    expect(on_button(editor).nth(0)).to_be_visible()
    expect(on_button(editor).nth(1)).to_be_hidden()
    click_at(editor, missing)
    editor.button("Remove image").click()
    assert editor.file == only(there, missing | {"settings": {}})


def test_not_an_image(open_editor):
    editor = open_editor(only(slack()))
    editor.click(SLACK_NAME)
    choose(editor, "Choose image…", b"Not an image")
    expect(editor.settings).to_contain_text("an image that can be shown")
    assert editor.saves == []
    choose(editor, "Choose image…", picture(editor, 10, 10))
    expect(on_button(editor)).to_be_visible()
    expect(editor.settings).not_to_contain_text("an image that can be shown")


def test_image_that_cannot_be_saved(open_editor):
    editor = open_editor(only(slack()))
    editor.click(SLACK_NAME)
    editor.page.evaluate("mac.fail = 'The disk is full'")
    choose(editor, "Choose image…", picture(editor, 10, 10))
    expect(editor.settings).to_contain_text("The disk is full")
    expect(editor.button("Choose image…")).to_be_visible()
    assert editor.saves == []


def test_image_goes_to_the_button_it_was_chosen_for(open_editor):
    """Also if another one was clicked before it was saved."""
    first, second = slack(), slack(name="slack-2", x=24)
    editor = open_editor(only(first, second))
    click_at(editor, first)
    editor.mac("mac.hold = new Promise((done) => { mac.release = done; })")
    choose(editor, "Choose image…", picture(editor, 10, 10))
    click_at(editor, second)
    expect(on_button(editor).nth(0)).to_be_hidden()
    editor.page.evaluate("mac.release()")
    expect(on_button(editor).nth(0)).to_be_visible()
    assert editor.file == only(first | {"settings": {"image": "1.png"}}, second)
