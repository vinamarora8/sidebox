"""Focus timers: each `timer` widget counts down on its own, and the Mac plays a sound at the end.

Topic: timer.state, which each timer gets for itself.
Action: timer.toggle, which starts a timer, or puts it back to idle.

How long it runs is in the settings of a `timer` widget. Timers aren't saved, so they're all idle
after the helper restarts.
"""

import logging
import math
import subprocess
import time
from dataclasses import dataclass

from sidebox_host.choices import Choices
from sidebox_host.link import Link
from sidebox_host.providers.base import Provider

# How long a timer can run, in minutes. The default has no setting, and its name is in design.js
DEFAULT = "25"
OTHERS = ("5", "15", "45", "60")

PLAY_SOUND = ["/usr/bin/afplay", "/System/Library/Sounds/Glass.aiff"]

log = logging.getLogger(__name__)


def seconds() -> float:
    """Unlike time.monotonic(), this one goes on while the Mac sleeps."""
    return time.clock_gettime(time.CLOCK_MONOTONIC)


def play_sound() -> None:
    subprocess.Popen(PLAY_SOUND)  # without waiting for it to end


def length_min(settings: dict) -> int:
    """How long a timer with these settings runs."""
    minutes = settings.get("minutes")
    return int(minutes if minutes in OTHERS else DEFAULT)


@dataclass
class Countdown:
    """A timer that isn't idle: it runs, or its time is up."""

    start: float  # in seconds()
    length_min: int
    done: bool = False

    def left(self) -> float:
        """From 1 at the start to 0 at the end."""
        return max(0.0, 1 - (seconds() - self.start) / (60 * self.length_min))


class Timer(Provider):
    name = "timer"
    widgets = ("timer",)

    def __init__(self) -> None:
        self.settings: dict[str, dict] = {}  # of every timer, by its name
        self.countdowns: dict[str, Countdown] = {}  # by name, without the idle ones
        self.sent: dict[str, dict] = {}  # the last state each timer got, by its name

    @property
    def choices(self) -> Choices:
        lengths = [{"value": each, "label": f"{each} minutes"} for each in OTHERS]
        return {"timer": {"minutes": lengths}}

    def on_settings(self, widgets: list[dict]) -> None:
        self.settings = {widget["name"]: widget.get("settings", {}) for widget in widgets}
        # The next timer may get the name of one that left
        self.countdowns = {
            name: countdown for name, countdown in self.countdowns.items() if name in self.settings
        }
        self.sent = {name: sent for name, sent in self.sent.items() if name in self.settings}

    def on_connect(self, board: Link) -> None:
        self.sent = {}
        self.send_changes(board)

    def tick(self, board: Link, now: float) -> None:
        for countdown in self.countdowns.values():
            if not countdown.done and countdown.left() == 0:
                countdown.done = True
                play_sound()
        self.send_changes(board)

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        name = msg.get("widget")
        if action != "timer.toggle" or name not in self.settings:  # it may have just left
            log.warning("ignoring bad action %s", msg)
            return
        log.info("%s", msg)
        if name in self.countdowns:
            del self.countdowns[name]
        else:
            self.countdowns[name] = Countdown(seconds(), length_min(self.settings[name]))
        self.send_changes(board)  # right away: the board waits for it

    def state(self, name: str) -> dict:
        """The fields of timer.state."""
        countdown = self.countdowns.get(name)
        if countdown is None:
            return {"minutes": None, "percent": None}
        left = countdown.left()
        return {
            "minutes": math.ceil(left * countdown.length_min),
            "percent": math.ceil(left * 100),
        }

    def send_changes(self, board: Link) -> None:
        """Send every timer its state, if it isn't what it got last."""
        for name in self.settings:
            state = self.state(name)
            if state != self.sent.get(name):
                self.sent[name] = state
                board.send("timer.state", widget=name, **state)
