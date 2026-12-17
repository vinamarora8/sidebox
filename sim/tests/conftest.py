"""Gives every test a simulator that was just built."""

from pathlib import Path

import pytest
from simulator import Simulator, build


def pytest_sessionstart(session: pytest.Session) -> None:
    """Only once, before xdist starts its workers. Those come here too."""
    if not hasattr(session.config, "workerinput"):
        build()


@pytest.fixture
def sim(tmp_path: Path) -> Simulator:
    return Simulator(tmp_path)
