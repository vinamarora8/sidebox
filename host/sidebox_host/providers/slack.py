"""Slack: opens it on the Mac, in the workspace of the button that was tapped.

Action: slack.open.

The workspace is in the settings of a `slack` widget: its id, e.g. "T0123ABCD". Without one, Slack
just comes to the front.
"""

import logging
import re
import subprocess

from sidebox_host.link import Link
from sidebox_host.providers.base import Provider

APP = ["-b", "com.tinyspeck.slackmacgap"]  # its bundle id
WORKSPACE_ID = re.compile("T[0-9A-Z]+")

log = logging.getLogger(__name__)


def what_to_open(settings: dict) -> list[str]:
    """The arguments for `open`, for a button with these settings."""
    workspace = settings.get("workspace")
    if workspace is None:
        return APP
    # It ends up in a link, so nothing else may get in there
    if not isinstance(workspace, str) or not WORKSPACE_ID.fullmatch(workspace):
        log.warning("not the id of a Slack workspace: %r. It looks like T0123ABCD", workspace)
        return APP
    return [f"slack://open?team={workspace}"]


class Slack(Provider):
    name = "slack"
    widgets = ("slack",)

    def __init__(self) -> None:
        self.settings: dict[str, dict] = {}  # of every button, by its name

    def on_settings(self, widgets: list[dict]) -> None:
        self.settings = {widget["name"]: widget.get("settings", {}) for widget in widgets}

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        if action != "slack.open":
            log.warning("ignoring bad action %s", msg)
            return
        log.info("%s", msg)
        settings = self.settings.get(msg.get("widget"), {})  # it may have just left the layout
        subprocess.Popen(["/usr/bin/open", *what_to_open(settings)])  # without waiting for Slack
