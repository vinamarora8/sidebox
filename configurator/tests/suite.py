"""The page's test suite: the tests in here, and each widget's own (widgets/*/test_editor.py).

Opens the editor for a test.

The tests of the page run in WebKit, which is what the app uses (see ../pytest.ini), with real mouse
and keyboard input. The page talks to a fake Mac (fake_mac.py), so nothing here touches the real
layout file.

This is a pytest plugin (see ../pytest.ini) and not a conftest.py, because that would only be for
the tests next to it.
"""

from pathlib import Path

import pytest
from editor import Editor
from fake_mac import DEFAULT_LAYOUT
from playwright.sync_api import Page, expect
from sidebox_host.layout_file import check

TESTS = Path(__file__).parent

expect.set_options(timeout=2000)


def pytest_configure(config: pytest.Config) -> None:
    """Whoever runs all of configurator/tests/ also gets the widgets' tests, or they'd be easy to
    miss."""
    folder = config.invocation_params.dir
    if any(TESTS.is_relative_to((folder / arg).resolve()) for arg in config.args):
        config.args.append(str(TESTS.parents[1] / "widgets"))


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


@pytest.fixture
def open_dialog(open_editor):
    """The editor, with the dialog in front."""

    def open_it(*args, **state) -> Editor:
        editor = open_editor(*args, **state)
        editor.settle()
        editor.run("preferences")
        expect(editor.preferences).to_be_visible()
        return editor

    return open_it
