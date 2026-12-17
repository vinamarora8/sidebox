"""Opens the editor for a test.

The tests of the page run in WebKit, which is what the app uses (see ../pytest.ini), with real mouse
and keyboard input. The page talks to a fake Mac (fake_mac.py), so nothing here touches the real
layout file.
"""

import pytest
from editor import Editor
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import Page, expect
from sidebox_host.layout_file import check

expect.set_options(timeout=2000)


@pytest.fixture
def open_editor(page: Page):
    editors = []

    def open_editor(layout: dict = DEFAULT_LAYOUT, **state) -> Editor:
        editors.append(Editor(page, layout, **state))
        return editors[-1]

    yield open_editor
    for editor in editors:
        assert editor.errors == []
        for save in editor.saves:
            check(save)  # the helper's rules: no overlaps, nothing off the screen, ...
