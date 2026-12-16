"""Tells the Mac app what a setting can be set to, where only the Mac knows (e.g. the workspaces in
Slack).

It's a file (CHOICES) that only the helper writes, and that the app (configurator/mac/) only reads.
It has what the providers offer (`choices` in providers/base.py), by the `type` of the widget:

    {"slack": [{"value": "T0123", "label": "My lab"}, ...]}

`value` is what goes into the widget's settings, and `label` is what to call it.
"""

import json
import logging
from pathlib import Path

from sidebox_host.layout_file import LAYOUT, LayoutError, write_at_once

CHOICES = LAYOUT.with_name("choices.json")

log = logging.getLogger(__name__)


class ChoicesFile:
    def __init__(self, file: Path = CHOICES) -> None:
        self.file = file
        self.written: dict | None = None

    def update(self, choices: dict[str, list[dict]]) -> None:
        """Call this all the time. It only writes the file when something is different."""
        if choices == self.written:
            return
        self.written = choices  # also if it fails: trying again 50 times a second wouldn't help
        try:
            write_at_once(self.file, json.dumps(choices, ensure_ascii=False, indent=2) + "\n")
        except LayoutError as e:
            log.warning("the app can't offer the latest choices: %s", e)
