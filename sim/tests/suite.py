"""The simulator's test suite: the tests in here, and each widget's own (widgets/*/test_board.py).

Gives every test a simulator that was just built. This is a pytest plugin (see sim/pytest.ini) and
not a conftest.py, because that would only be for the tests next to it.
"""

from pathlib import Path

import pytest
from simulator import REPO, Simulator, build

TESTS = Path(__file__).parent


def pytest_configure(config: pytest.Config) -> None:
    """Whoever runs all of sim/tests/ also gets the widgets' tests, or they'd be easy to miss."""
    folder = config.invocation_params.dir
    if any(TESTS.is_relative_to((folder / arg).resolve()) for arg in config.args):
        config.args.append(str(REPO / "widgets"))


def pytest_sessionstart(session: pytest.Session) -> None:
    """Only once, before xdist starts its workers. Those come here too."""
    if not hasattr(session.config, "workerinput"):
        build()


@pytest.fixture
def sim(tmp_path: Path) -> Simulator:
    return Simulator(tmp_path)
