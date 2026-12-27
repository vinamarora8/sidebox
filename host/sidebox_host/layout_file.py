"""The layout file: where it is, what may be in it, and reading and writing it.

The helper uses it as a module. Sidebox uses the bundled Python. Sidebox Dev uses the Mac's own
Python, so this has to work with Python 3.9 and no packages:

    python3 -m sidebox_host.layout_file read FILE    prints {"layout", "defaultLayout"}, or "error"
                                                     instead of "layout" if FILE has a mistake
    python3 -m sidebox_host.layout_file save FILE    writes the layout from stdin to FILE

If it fails, the last line on stderr says why, for the user.

Checked here: the positions, the pages, the names, the settings of the sidebox itself (rotation,
FPS counter and background), and that the board can take the message at all. The board skips widgets
it doesn't know.
"""

import itertools
import json
import os
import re
import sys
from pathlib import Path

from sidebox_host.protocol import HEADER_LEN, MAX_JSON_LEN, encode_json

LAYOUT = Path.home() / "Library/Application Support/sidebox/layout.json"
DEFAULT = Path(__file__).with_name("default_layout.json")

SCREEN = 720  # px, both ways
ROTATIONS = (0, 90, 180, 270)  # degrees, clockwise
MAX_PAGES = 10  # as in ui/pager.h


class LayoutError(Exception):
    """What's wrong with a layout file, for the user."""


def load(file: Path) -> dict:
    """What's in a layout file, or the default layout if it doesn't exist."""
    try:
        content = file.read_bytes()
    except FileNotFoundError:
        content = DEFAULT.read_bytes()
    except OSError as e:
        raise LayoutError(f"can't read it ({e.strerror})") from e
    return parse(content)


def save(layout: dict, file: Path) -> None:
    try:
        write_in_one_go(to_text(layout), file)
    except OSError as e:
        raise LayoutError(f"can't write the file ({e.strerror})") from e


def write_in_one_go(text: str, file: Path) -> None:
    """Write a file so that nobody ever reads half of it."""
    file = file.resolve()  # if it's a link, keep it one
    new = file.with_name(f"{file.name}.new")
    file.parent.mkdir(parents=True, exist_ok=True)
    new.write_text(text, encoding="utf-8")
    os.replace(new, file)


def parse(content: bytes) -> dict:
    try:
        layout = json.loads(content)
    except (ValueError, RecursionError) as e:
        raise LayoutError(f"not valid JSON ({e})") from e
    if not isinstance(layout, dict) or not isinstance(layout.get("widgets"), list):
        raise LayoutError('it has no list of "widgets"')
    check(layout)
    return layout


def page_of(widget: dict) -> int:
    """Which page a widget is on, counted from 0. Without a `page`, it's on the first one."""
    return widget.get("page", 0)


def name_of(widget: dict) -> str:
    """What tells a widget apart from the others in its layout. Without a `name` it's named after
    its kind: `clock`, or `macro-mic` if its type has several."""
    kind = f"{widget['type']}-{widget['id']}" if widget.get("id") else widget["type"]
    return widget.get("name") or kind


def with_names(layout: dict) -> dict:
    """The layout with a name for every widget, which is what the board and the providers get. The
    file only has the ones that the user gave."""
    widgets = [{**widget, "name": name_of(widget)} for widget in layout["widgets"]]
    return {**layout, "widgets": widgets}


def message(layout: dict) -> dict:
    """What the board gets to know about a layout (one from with_names()): the fields of the
    `layout` topic. Not the settings: those are for the helper's providers, which send the board
    what to show."""
    return {
        "rotation": layout.get("rotation", 0),
        "show_fps": layout.get("show_fps", False),
        "widgets": [without_settings(widget) for widget in layout["widgets"]],
    }


def without_settings(widget: dict) -> dict:
    return {name: value for name, value in widget.items() if name != "settings"}


def to_text(layout: dict) -> str:
    """The layout as JSON with one widget per line, so that it's easy to edit by hand."""

    def dumps(value: object) -> str:
        return json.dumps(value, ensure_ascii=False)

    widgets = ",\n".join(f"    {dumps(widget)}" for widget in layout["widgets"])
    fields = {name: dumps(value) for name, value in layout.items()}
    fields["widgets"] = f"[\n{widgets}\n  ]"
    lines = ",\n".join(f"  {dumps(name)}: {text}" for name, text in fields.items())
    return f"{{\n{lines}\n}}\n"


def check(layout: dict) -> None:
    """Raise LayoutError unless the board can be set up that way, every widget has its own name and
    its own place on the screen, and it all fits in one message."""
    rotation, widgets = layout.get("rotation", 0), layout["widgets"]
    if type(rotation) is not int or rotation not in ROTATIONS:
        raise LayoutError(f"the rotation has to be 0, 90, 180 or 270, not {json.dumps(rotation)}")
    if not isinstance(layout.get("show_fps", False), bool):
        show_fps = json.dumps(layout["show_fps"], ensure_ascii=False)
        raise LayoutError(f"show_fps has to be true or false, not {show_fps}")
    check_background(layout.get("background", {}))
    for widget in widgets:
        check_widget(widget)
    for a, b in itertools.combinations(widgets, 2):
        if name_of(a) == name_of(b):
            name = json.dumps(name_of(a), ensure_ascii=False)
            raise LayoutError(f'two widgets are named {name}: give one of them another "name"')
        if page_of(a) == page_of(b) and overlap(a, b):
            raise LayoutError(f"{name_of(a)} and {name_of(b)} overlap")
    length = len(encode_json({"topic": "layout", **message(with_names(layout))})) - HEADER_LEN
    if length > MAX_JSON_LEN:
        raise LayoutError(f"too long for the board ({length} bytes, {MAX_JSON_LEN} at most)")


def check_background(background: object) -> None:
    if not isinstance(background, dict):
        raise LayoutError("background has to be an object")
    if not isinstance(background.get("artwork", True), bool):
        raise LayoutError("background.artwork has to be true or false")
    if "color" in background:
        color = background["color"]
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise LayoutError("background.color has to be a color like #07080b")


def check_widget(widget: object) -> None:
    # Not isinstance() for the numbers: in Python, True is an int
    if (
        not isinstance(widget, dict)
        or not isinstance(widget.get("type"), str)
        or not isinstance(widget.get("id", ""), str)
        or any(type(widget.get(key)) is not int for key in ("x", "y", "w", "h"))
    ):
        raise LayoutError(f"not a widget with a type, x, y, w and h (in px): {widget}")
    page = page_of(widget)
    if type(page) is not int or not 0 <= page < MAX_PAGES:
        raise LayoutError(f"a page has to be 0 to {MAX_PAGES - 1}, not {json.dumps(page)}")
    if not isinstance(widget.get("name", ""), str):
        raise LayoutError(f"the name of a widget has to be text, not {json.dumps(widget['name'])}")
    # The board has little memory for nested lists, and can't read Python's NaN and Infinity
    fields = without_settings(widget).values()
    if not all(isinstance(value, (str, int, type(None))) for value in fields):
        name = name_of(widget)
        raise LayoutError(f"{name} has a field that isn't text, a whole number or a bool")
    if not isinstance(widget.get("settings", {}), dict):
        raise LayoutError(f"the settings of {name_of(widget)} aren't an object")
    x, y, w, h = widget["x"], widget["y"], widget["w"], widget["h"]
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > SCREEN or y + h > SCREEN:
        raise LayoutError(f"{name_of(widget)} isn't completely on the screen")


def identity(widget: dict) -> tuple:
    """Widgets in two layouts with the same one are the same widget, wherever they are. The board
    goes by the same three. The name alone isn't enough: the next layout can give it to another
    kind."""
    return widget["type"], widget.get("id", ""), name_of(widget)


def overlap(a: dict, b: dict) -> bool:
    return (
        a["x"] < b["x"] + b["w"]
        and b["x"] < a["x"] + a["w"]
        and a["y"] < b["y"] + b["h"]
        and b["y"] < a["y"] + a["h"]
    )


def main() -> None:
    _, command, path = sys.argv
    file = Path(path)
    try:
        if command == "save":
            save(parse(sys.stdin.buffer.read()), file)
            return
        state = {"defaultLayout": load(DEFAULT)}
        try:
            state["layout"] = load(file)
        except LayoutError as e:
            state["error"] = str(e)
        print(json.dumps(state))
    except LayoutError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
