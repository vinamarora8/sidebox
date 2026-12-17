"""Builds the simulator, and runs it for a test. What its options do is in sim/main.c."""

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).parents[2]
BUILD = REPO / "sim/build"
SIMULATOR = BUILD / "sidebox-sim"
SCENES = BUILD / "screens"
PAIRS = BUILD / "pairs"

# Layouts for the tests
DEFAULT = "--layout host/sidebox_host/default_layout.json"
FLIPPED = "--layout sim/layouts/flipped.json"  # the default one, turned by 180 degrees
FEW = "--layout sim/layouts/few.json"  # only the player and the lock button, both somewhere else
EMPTY = "--layout sim/layouts/empty.json"


def pair(kind: str) -> str:
    """A layout with two of a kind of widget (`player`, `macro-mic`, ...).

    The first one is in the top left corner and the second one (`player-2`) in the bottom right one.
    The simulator makes these for every kind that there is, so a new widget gets them too.
    """
    return f"--layout sim/build/pairs/{kind}.json"


def swapped_pair(kind: str) -> str:
    """The same two, the other way around."""
    return pair(f"swapped/{kind}")


def build() -> None:
    if not (BUILD / "build.ninja").exists():
        run_or_exit("cmake", "-S", "sim", "-B", "sim/build", "-G", "Ninja")
    run_or_exit("cmake", "--build", "sim/build", "--", "--quiet")
    shutil.rmtree(PAIRS, ignore_errors=True)
    (PAIRS / "swapped").mkdir(parents=True)
    run_or_exit(SIMULATOR, "--write-pairs", PAIRS)
    SCENES.mkdir(exist_ok=True)


def run_or_exit(*command: str | Path) -> None:
    result = subprocess.run(
        command, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    if result.returncode:
        pytest.exit(f"can't build the simulator:\n{result.stdout}", returncode=1)


class Simulator:
    """Every run ends with a screenshot in `folder`, which pytest keeps if the test fails."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.runs = 0

    def output(self, options: str, screenshot: Path) -> list[str]:
        command = [SIMULATOR, *options.split(), "--screenshot", screenshot]
        run = subprocess.run(command, cwd=REPO, check=True, stdout=subprocess.PIPE, text=True)
        return run.stdout.splitlines()

    def printed(self, what: str, options: str) -> list[str]:
        """What it said about something, e.g. "90" if it printed "rotation: 90"."""
        lines = self.output(options, self.next_screenshot())
        return [line.removeprefix(f"{what}: ") for line in lines if line.startswith(f"{what}: ")]

    def actions(self, options: str) -> list[str]:
        """The actions that the UI sent."""
        return self.printed("action", options)

    def save_scene(self, name: str, options: str) -> None:
        """A screenshot for people to look at, in sim/build/screens/."""
        self.output(options, SCENES / f"{name}.png")

    def assert_same(self, first: str, second: str) -> None:
        """Two runs that end on the same screen."""
        __tracebackhide__ = True
        one, other = self.screenshot(first), self.screenshot(second)
        if one.read_bytes() != other.read_bytes():
            pytest.fail(f"these should look the same:\n  {one}: {first}\n  {other}: {second}")

    def assert_different(self, first: str, second: str) -> None:
        """Two runs that don't."""
        __tracebackhide__ = True
        one, other = self.screenshot(first), self.screenshot(second)
        if one.read_bytes() == other.read_bytes():
            pytest.fail(f"these shouldn't look the same:\n  {one}: {first}\n  {other}: {second}")

    def screenshot(self, options: str) -> Path:
        path = self.next_screenshot()
        self.output(options, path)
        return path

    def next_screenshot(self) -> Path:
        self.runs += 1
        return self.folder / f"{self.runs}.png"
