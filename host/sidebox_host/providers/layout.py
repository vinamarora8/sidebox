"""Layout: where the widgets go on the board.

Topic: layout.

It comes from a file (LAYOUT), which is read again all the time, so the board rearranges as soon as
it's saved. Without one it's DEFAULT, which has the positions from LAYOUT in design/layout.js.
A file with a mistake changes nothing on the board, and the log says what's wrong with it.

What may be in the file is checked in layout_file.py.
"""

import logging
from pathlib import Path

from sidebox_host.layout_file import DEFAULT, LAYOUT, LayoutError, label, load
from sidebox_host.link import Link
from sidebox_host.providers.base import Provider

POLL_S = 0.1  # a read takes well under 1ms

log = logging.getLogger(__name__)


class Layout(Provider):
    name = "layout"

    def __init__(self, file: Path = LAYOUT) -> None:
        self.file = file
        self.widgets = load(DEFAULT)["widgets"]  # the last good ones
        self.last_error = ""
        self.next_poll = 0.0

    def on_connect(self, board: Link) -> None:
        self.reload()
        self.send(board)

    def tick(self, board: Link, now: float) -> None:
        if now >= self.next_poll:
            self.next_poll = now + POLL_S
            if self.reload():
                self.send(board)

    def reload(self) -> bool:
        """Read the file again. Returns whether the layout is a new one."""
        try:
            widgets = load(self.file)["widgets"]
        except LayoutError as e:
            if str(e) != self.last_error:  # say it once, not every POLL_S
                log.warning("ignoring %s: %s", self.file, e)
            self.last_error = str(e)
            return False
        self.last_error = ""
        if widgets == self.widgets:
            return False
        self.widgets = widgets
        log.info("new layout: %s", ", ".join(label(w) for w in widgets) or "no widgets")
        return True

    def send(self, board: Link) -> None:
        board.send("layout", widgets=self.widgets)
