"""The helper's test suite: the tests in here, and each widget's own (widgets/*/test_*.py)."""

from pathlib import Path

import pytest
from sidebox_host.providers import WIDGETS

TESTS = Path(__file__).parent


def pytest_configure(config: pytest.Config) -> None:
    """Whoever runs all of host/tests/ also gets the widgets' tests, or they'd be easy to miss.

    That's every test file there, except for those of the other suites. So one with a typo in its
    name fails in here, instead of never running."""
    folder = config.invocation_params.dir
    if any(TESTS.is_relative_to((folder / arg).resolve()) for arg in config.args):
        config.args.append(str(WIDGETS))
        others = [str(WIDGETS / "*" / name) for name in ("test_board.py", "test_editor.py")]
        config.option.ignore_glob = [*(config.option.ignore_glob or []), *others]
