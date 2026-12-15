"""Layout: where the widgets go on the board.

Topic: layout.

It comes from a file (LAYOUT), which is read again all the time, so the board rearranges as soon as
it's saved. Without one it's DEFAULT, which has the positions from "Layout" in design/style.css. A
file with a mistake changes nothing on the board, and the log says what's wrong with it.

Checked here: the positions, and that the board can take the message at all. Which widgets there are
is up to the board: it skips the ones it doesn't know.
"""

import itertools
import json
import logging
from pathlib import Path

from sidebox_host.link import Link
from sidebox_host.protocol import HEADER_LEN, MAX_JSON_LEN, encode_json
from sidebox_host.providers.base import Provider

LAYOUT = Path.home() / "Library/Application Support/sidebox/layout.json"
DEFAULT = Path(__file__).parents[1] / "default_layout.json"

POLL_S = 0.1  # a read takes well under 1ms
SCREEN = 720  # px, both ways

log = logging.getLogger(__name__)


class LayoutError(Exception):
    """What's wrong with a layout file, for the user."""


def load(file: Path) -> list[dict]:
    """The widgets in a layout file, or the default ones if it doesn't exist."""
    try:
        content = file.read_bytes()
    except FileNotFoundError:
        content = DEFAULT.read_bytes()
    except OSError as e:
        raise LayoutError(f"can't read it ({e.strerror})") from e
    try:
        layout = json.loads(content)
    except (ValueError, RecursionError) as e:
        raise LayoutError(f"not valid JSON ({e})") from e
    if not isinstance(layout, dict) or not isinstance(layout.get("widgets"), list):
        raise LayoutError('it has no list of "widgets"')
    check(layout["widgets"])
    return layout["widgets"]


def check(widgets: list) -> None:
    """Raise LayoutError unless every widget has its own place on the screen, and the board can take
    them all in one message."""
    for widget in widgets:
        check_widget(widget)
    for a, b in itertools.combinations(widgets, 2):
        if (a["type"], a.get("id")) == (b["type"], b.get("id")):
            raise LayoutError(f"{label(a)} is in it twice")
        if overlap(a, b):
            raise LayoutError(f"{label(a)} and {label(b)} overlap")
    length = len(encode_json({"topic": "layout", "widgets": widgets})) - HEADER_LEN
    if length > MAX_JSON_LEN:
        raise LayoutError(f"too long for the board ({length} bytes, {MAX_JSON_LEN} at most)")


def check_widget(widget: object) -> None:
    # Not isinstance() for the numbers: in Python, True is an int
    if (
        not isinstance(widget, dict)
        or not isinstance(widget.get("type"), str)
        or not isinstance(widget.get("id", ""), str)
        or any(type(widget.get(key)) is not int for key in ("x", "y", "w", "h"))
    ):
        raise LayoutError(f"not a widget with a type, x, y, w and h (in px): {widget}")
    # The board has little memory for nested lists, and can't read Python's NaN and Infinity
    if not all(isinstance(value, str | int | None) for value in widget.values()):
        raise LayoutError(f"{label(widget)} has a field that isn't text, a whole number or a bool")
    x, y, w, h = widget["x"], widget["y"], widget["w"], widget["h"]
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > SCREEN or y + h > SCREEN:
        raise LayoutError(f"{label(widget)} isn't completely on the screen")


def label(widget: dict) -> str:
    """What to call a widget in the log: `clock`, or `macro mic` if its type has several."""
    return f"{widget['type']} {widget.get('id', '')}".strip()


def overlap(a: dict, b: dict) -> bool:
    return (
        a["x"] < b["x"] + b["w"]
        and b["x"] < a["x"] + a["w"]
        and a["y"] < b["y"] + b["h"]
        and b["y"] < a["y"] + a["h"]
    )


class Layout(Provider):
    name = "layout"

    def __init__(self, file: Path = LAYOUT) -> None:
        self.file = file
        self.widgets = load(DEFAULT)  # the last good ones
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
            widgets = load(self.file)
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
