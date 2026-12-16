"""Tells the Mac app (configurator/mac/) what a setting can be set to, where only the Mac knows:
e.g. the workspaces in Slack.

It's a file (CHOICES) that only the helper writes. It has what the providers offer (`choices` in
providers/base.py), by the widget's `type` and the name of the setting:

    {"slack": {"workspace": [{"value": "T0123ABCD", "label": "My lab"}, ...]}}

`value` is what goes into the settings, and `label` is what the user sees. There can be more about
each, for the app to show: a Slack workspace also has its `icon`, and `icon_with_white` if that one
looks different. Both are data: URLs.
"""

import json
import logging
from pathlib import Path

from sidebox_host.layout_file import LAYOUT, write_in_one_go

CHOICES = LAYOUT.with_name("choices.json")

# {type: {setting: [{"value", "label"}, ...]}}, like in the file
Choices = dict[str, dict[str, list[dict]]]

log = logging.getLogger(__name__)


class ChoicesFile:
    def __init__(self, file: Path = CHOICES) -> None:
        self.file = file
        self.last: dict | None = None  # None: what's in the file may be from an older helper

    def update(self, choices: Choices) -> None:
        """Call this all the time. It only writes the file when the choices are different, and once
        after the helper started."""
        if choices == self.last:
            return
        self.last = choices  # also if it fails, or it would try again 50 times a second
        try:
            write_in_one_go(json.dumps(choices, indent=2) + "\n", self.file)
        except OSError as e:
            log.warning("the Mac app won't have the latest choices: %s", e)
