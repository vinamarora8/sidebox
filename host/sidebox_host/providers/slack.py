"""Slack: opens it on the Mac, in the workspace of the button that was tapped.

Action: slack.open.

The workspace is in the settings of a `slack` widget: its id, e.g. "T0123ABCD". Without one, Slack
just comes to the front.

The ones to choose from come from a file that the Slack app keeps for itself (STATE). It isn't
documented, so after an update of Slack there may be none until this is fixed.
"""

import json
import logging
import re
import subprocess
from pathlib import Path

from sidebox_host.choices import Choices
from sidebox_host.link import Link
from sidebox_host.providers.base import Provider

APP = ["-b", "com.tinyspeck.slackmacgap"]  # its bundle id
WORKSPACE_ID = re.compile("T[0-9A-Z]+")
STATE = Path.home() / "Library/Application Support/Slack/storage/root-state.json"
POLL_S = 5.0  # how often to look for new workspaces. It takes ~1ms

log = logging.getLogger(__name__)


class StateError(Exception):
    """Slack's file isn't what we expect."""


def is_workspace_id(value: object) -> bool:
    """Whether a tap can open it. It ends up in a link, so nothing else may get in there."""
    return isinstance(value, str) and WORKSPACE_ID.fullmatch(value) is not None


def parse_workspaces(content: bytes) -> list[dict]:
    """The workspaces in Slack's file that a button can open, in Slack's order, as `choices`."""
    try:
        found = sorted(json.loads(content)["workspaces"].values(), key=lambda each: each["order"])
        workspaces = [
            {"value": each["id"], "label": each["name"]}
            for each in found
            if is_workspace_id(each["id"])
        ]
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        # Not its repr(): that can have the whole file in it
        raise StateError(f"Slack's file isn't what we expect ({type(e).__name__}: {e})") from e
    if found and not workspaces:
        raise StateError("no workspace in Slack's file has an id like T0123ABCD")
    return workspaces


def what_to_open(settings: dict) -> list[str]:
    """The arguments for `open`, for a button with these settings."""
    workspace = settings.get("workspace")
    if workspace is None:
        return APP
    if not is_workspace_id(workspace):
        log.warning("not the id of a Slack workspace: %r. It looks like T0123ABCD", workspace)
        return APP
    return [f"slack://open?team={workspace}"]


class Slack(Provider):
    name = "slack"
    widgets = ("slack",)

    def __init__(self, file: Path = STATE) -> None:
        self.settings: dict[str, dict] = {}  # of every button, by its name
        self.file = file
        self.workspaces: list[dict] = []
        self.next_poll = 0.0
        self.last_error = ""

    @property
    def choices(self) -> Choices:
        return {"slack": {"workspace": self.workspaces}}

    def on_settings(self, widgets: list[dict]) -> None:
        self.settings = {widget["name"]: widget.get("settings", {}) for widget in widgets}

    def tick(self, board: Link, now: float) -> None:
        if now < self.next_poll:
            return
        self.next_poll = now + POLL_S
        try:
            self.workspaces = parse_workspaces(self.file.read_bytes())
            self.last_error = ""
        except (OSError, StateError) as e:
            self.workspaces = []
            if str(e) != self.last_error:  # say it once, not every POLL_S
                log.warning("no workspaces to choose from in the Mac app: %s", e)
            self.last_error = str(e)

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        if action != "slack.open":
            log.warning("ignoring bad action %s", msg)
            return
        log.info("%s", msg)
        settings = self.settings.get(msg.get("widget"), {})  # it may have just left the layout
        subprocess.Popen(["/usr/bin/open", *what_to_open(settings)])  # without waiting for Slack
