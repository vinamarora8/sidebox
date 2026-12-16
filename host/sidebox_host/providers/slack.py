"""Slack: how many mentions and direct messages are unread, per workspace.

Topic: slack.unread. Action: slack.open, which brings Slack to the front.

The numbers come from a file that the Slack app keeps for itself (STATE), with what it counts for
its badge in the Dock. So there's no login, and nothing is asked from Slack. But nobody promises
that the file stays the way it is: after an update of Slack there may be no numbers until this is
fixed.

Each corner of the `slack` widget can have a badge. Its settings say what each one counts: ALL, OFF
or the id of a workspace.
"""

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from AppKit import NSRunningApplication

from sidebox_host.link import Link
from sidebox_host.providers.base import Provider

STATE = Path.home() / "Library/Application Support/Slack/storage/root-state.json"
BUNDLE_ID = "com.tinyspeck.slackmacgap"
POLL_S = 1.0  # looking at the file's date takes next to nothing. Reading it takes ~1ms

ALL, OFF = "all", "off"
CORNERS = {"top_left": OFF, "top_right": ALL, "bottom_left": OFF, "bottom_right": OFF}  # by default

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Workspace:
    id: str
    name: str
    unread: int


class StateError(Exception):
    """Slack's file isn't what we expect."""


def parse_state(content: bytes) -> list[Workspace]:
    """The workspaces you're signed in to, in the order that Slack shows them."""
    try:
        state = json.loads(content)
        unread = {
            team_id: int(team["unreads"]["unreadHighlights"])
            for team_id, team in state["webapp"]["teams"].items()
            if "unreads" in team  # a new one may not have it yet
        }
        # `teams` also has ones that you've left
        workspaces = [
            Workspace(w["id"], w["name"], unread.get(w["id"], 0))
            for w in sorted(state["workspaces"].values(), key=lambda w: w["order"])
        ]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise StateError(repr(e)) from e
    if workspaces and not unread:  # 0 everywhere would look like good news
        raise StateError("it has no unread counts")
    return workspaces


def is_running() -> bool:
    return len(NSRunningApplication.runningApplicationsWithBundleIdentifier_(BUNDLE_ID)) > 0


class Slack(Provider):
    name = "slack"
    widgets = ("slack",)

    def __init__(self, file: Path = STATE) -> None:
        self.file = file
        self.settings: dict = {}
        self.workspaces: list[Workspace] = []
        self.current = False  # whether their numbers are the ones that Slack has now
        self.seen: tuple | None = None  # which version of the file they are from
        self.sent: dict | None = None
        self.next_poll = 0.0
        self.last_error = ""

    def on_settings(self, widgets: list[dict]) -> None:
        self.settings = widgets[0].get("settings", {}) if widgets else {}

    def on_connect(self, board: Link) -> None:
        self.send(board)

    def tick(self, board: Link, now: float) -> None:
        if now >= self.next_poll:
            self.next_poll = now + POLL_S
            self.poll()
        if self.shown() != self.sent:
            self.send(board)

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        if action != "slack.open":
            log.warning("ignoring bad action %s", msg)
            return
        log.info("%s", msg)
        subprocess.Popen(["/usr/bin/open", "-b", BUNDLE_ID])  # without waiting for it

    def poll(self) -> None:
        readable = self.read()
        # The file keeps its last numbers when Slack quits
        self.current = readable and is_running()

    def read(self) -> bool:
        """Read the file again if it's a new one. Returns whether `workspaces` is what's in it."""
        try:
            info = self.file.stat()
            version = (info.st_ino, info.st_mtime_ns)
            if version != self.seen:
                self.workspaces = parse_state(self.file.read_bytes())
                self.seen = version
        except FileNotFoundError:  # no Slack on this Mac
            self.workspaces, self.seen = [], None
            return False
        except (OSError, StateError) as e:
            if str(e) != self.last_error:  # say it once, not every POLL_S
                log.warning("can't read Slack's unread counts: %s", e)
            self.last_error = str(e)
            return False
        self.last_error = ""
        return True

    @property
    def choices(self) -> dict[str, list[dict]]:
        return {"slack": [{"value": w.id, "label": w.name} for w in self.workspaces]}

    def shown(self) -> dict[str, int | None]:
        """The number for each corner. None: no badge, or we don't know."""
        return {
            corner: self.count(self.settings.get(corner, default))
            for corner, default in CORNERS.items()
        }

    def count(self, setting: object) -> int | None:
        counted = [w.unread for w in self.workspaces if setting in (ALL, w.id)]
        return sum(counted) if counted and self.current else None

    def send(self, board: Link) -> None:
        self.sent = self.shown()
        board.send("slack.unread", **self.sent)
