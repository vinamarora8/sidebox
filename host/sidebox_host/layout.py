"""Layout: where the widgets go on the board, how its screen is turned, if it shows its FPS counter,
and the widgets' settings.

It comes from a file (LAYOUT), which is read again all the time, so everything follows as soon as
it's saved. Without one it's DEFAULT, which is only a place to start from.
A file with a mistake changes nothing, and the log says what's wrong with it.

This is the only place in the helper that reads the file. The main loop (app.py) has the one Layout:
it sends the board its part (topic: layout), and gives each provider the settings of its widgets.

What may be in the file is checked in layout_file.py. Names that are missing in it are filled in
when it's read, so the board and the providers get one for every widget.
"""

import logging
from pathlib import Path

from sidebox_host.layout_file import (
    DEFAULT,
    LAYOUT,
    LayoutError,
    identity,
    load,
    message,
    with_names,
)
from sidebox_host.link import Link

POLL_S = 0.1  # a read takes well under 1ms

log = logging.getLogger(__name__)


class Layout:
    def __init__(self, file: Path = LAYOUT) -> None:
        self.file = file
        self.current = with_names(load(DEFAULT))  # the last good one
        self.added: list[dict] = []  # its widgets that the one before didn't have
        self.last_error = ""
        self.next_poll = 0.0

    def poll(self, now: float) -> bool:
        """Call this all the time. Returns whether there is a new layout."""
        if now < self.next_poll:
            return False
        self.next_poll = now + POLL_S
        return self.reload()

    def reload(self) -> bool:
        """Read the file again. Returns whether the layout is a new one."""
        try:
            new = with_names(load(self.file))
        except LayoutError as e:
            if str(e) != self.last_error:  # say it once, not every POLL_S
                log.warning("ignoring %s: %s", self.file, e)
            self.last_error = str(e)
            return False
        self.last_error = ""
        if new == self.current:
            return False
        before = [identity(widget) for widget in self.current["widgets"]]
        self.added = [widget for widget in new["widgets"] if identity(widget) not in before]
        self.current = new
        widgets = ", ".join(w["name"] for w in new["widgets"]) or "no widgets"
        log.info("new layout, turned by %d degrees: %s", new.get("rotation", 0), widgets)
        return True

    def widgets(self, types: tuple[str, ...]) -> list[dict]:
        """The widgets of these types, with their settings."""
        return [widget for widget in self.current["widgets"] if widget["type"] in types]

    def has_added(self, types: tuple[str, ...]) -> bool:
        """Whether one of these types has a widget that wasn't in the layout before this one. A
        widget that only moved, or has other settings, was."""
        return any(widget["type"] in types for widget in self.added)

    def send(self, board: Link) -> None:
        board.send("layout", **message(self.current))
