"""The layout: what the board and the providers get for each state of the layout file."""

import json
import re
from pathlib import Path

import pytest
from sidebox_host import app
from sidebox_host.choices import ChoicesFile
from sidebox_host.layout import POLL_S, Layout
from sidebox_host.layout_file import DEFAULT, load, with_names
from sidebox_host.protocol import HEADER_LEN, MAX_JSON_LEN, encode_json
from sidebox_host.providers import Provider

DEFAULT_WIDGETS = with_names(load(DEFAULT))["widgets"]
WIDGETS = Path(__file__).parents[2] / "widgets"

# With the names that they get anyway, so that what's in the file is also what the board gets
CLOCK = {"type": "clock", "name": "clock", "x": 24, "y": 24, "w": 252, "h": 182}
MUTE = {"type": "mute", "name": "mute", "x": 584, "y": 584, "w": 112, "h": 112}
PLACE = {"x": CLOCK["x"], "y": CLOCK["y"]}


class Board:
    """Stands in for Link: remembers the layouts it was sent."""

    def __init__(self) -> None:
        self.layouts: list[list[dict]] = []
        self.rotations: list[int] = []
        self.shows_fps: list[bool] = []

    def send(self, topic: str, **fields) -> None:
        assert topic == "layout"
        self.layouts.append(fields["widgets"])
        self.rotations.append(fields["rotation"])
        self.shows_fps.append(fields["show_fps"])


class Helper:
    """Does with the layout what the helper's main loop does, with a file of its own."""

    def __init__(self, file: Path) -> None:
        self.file = file
        self.layout = Layout(file)
        self.board = Board()
        self.now = 0.0

    def save(self, *widgets: dict, **fields) -> None:
        self.file.write_text(json.dumps({"widgets": widgets, **fields}))

    def connect(self) -> list[list[dict]]:
        self.board.layouts.clear()
        self.layout.reload()
        self.layout.send(self.board)
        return self.board.layouts

    def poll(self) -> list[list[dict]]:
        """The layouts sent at the next poll."""
        self.board.layouts.clear()
        self.now += POLL_S
        if self.layout.poll(self.now):
            self.layout.send(self.board)
        return self.board.layouts


@pytest.fixture
def helper(tmp_path: Path) -> Helper:
    return Helper(tmp_path / "layout.json")


def test_no_file(helper: Helper):
    assert helper.connect() == [DEFAULT_WIDGETS]
    assert helper.poll() == []


def test_file(helper: Helper):
    helper.save(CLOCK, MUTE)
    assert helper.connect() == [[CLOCK, MUTE]]
    assert helper.poll() == []
    assert helper.connect() == [[CLOCK, MUTE]]  # again when it reconnects


def test_no_widgets(helper: Helper):
    helper.save()
    assert helper.connect() == [[]]


def test_widgets_may_touch_each_other_and_the_edges(helper: Helper):
    left = {**CLOCK, "x": 0, "y": 0, "w": 360, "h": 720}
    right = {**MUTE, "x": 360, "y": 0, "w": 360, "h": 720}
    helper.save(left, right)
    assert helper.connect() == [[left, right]]


def test_pages(helper: Helper):
    """The same place on another page is free. The first page is the one without a number."""
    pages = [CLOCK, {**MUTE, **PLACE, "page": 1}, {**MUTE, **PLACE, "name": "mute-2", "page": 9}]
    helper.save(*pages)
    assert helper.connect() == [pages]


def test_longest_layout_the_board_takes(helper: Helper):
    shortest = {"rotation": 0, "show_fps": False, "widgets": [{**CLOCK, "extra": ""}]}
    rest = len(encode_json({"topic": "layout", **shortest})) - HEADER_LEN
    longest = {**CLOCK, "extra": "x" * (MAX_JSON_LEN - rest)}
    helper.save(longest)
    assert helper.connect() == [[longest]]
    helper.save({**longest, "extra": longest["extra"] + "x"})
    assert helper.poll() == []


def test_rotation(helper: Helper):
    helper.save(CLOCK)
    helper.connect()
    for rotation in (90, 180, 270, 0):
        helper.save(CLOCK, rotation=rotation)
        assert helper.poll() == [[CLOCK]]  # also when the widgets stay where they are
        assert helper.poll() == []
    assert helper.board.rotations == [0, 90, 180, 270, 0]  # 0 without one in the file


def test_fps_counter(helper: Helper):
    helper.save(CLOCK)
    helper.connect()
    for show in (True, False):
        helper.save(CLOCK, show_fps=show)
        assert helper.poll() == [[CLOCK]]
    assert helper.board.shows_fps == [False, True, False]  # off without it in the file


def test_what_only_the_board_knows_is_passed_on(helper: Helper):
    widget = {**MUTE, "type": "macro", "id": "new", "icon": "new", "from": "a newer app"}
    helper.save({**CLOCK, "type": "weather"}, widget)
    assert helper.connect() == [[{**CLOCK, "type": "weather"}, widget]]


def unnamed(widget: dict) -> dict:
    return {field: value for field, value in widget.items() if field != "name"}


def test_missing_names_are_filled_in(helper: Helper):
    """For the board and for the providers, but not in the file."""
    lock = {**MUTE, "type": "macro", "id": "lock"}
    helper.save(unnamed(CLOCK), {**unnamed(lock), "settings": {"a": 1}}, {**RAIL, "name": ""})
    content = helper.file.read_text()
    named_lock = {**lock, "name": "macro-lock"}
    assert helper.connect() == [[CLOCK, named_lock, RAIL]]
    assert helper.layout.widgets(("clock",)) == [CLOCK]
    assert helper.layout.widgets(("macro",)) == [{**named_lock, "settings": {"a": 1}}]
    assert helper.file.read_text() == content


def test_default_layout_has_names_too(helper: Helper):
    """Also before the first file is read."""
    assert helper.layout.current["widgets"] == DEFAULT_WIDGETS
    names = [widget["name"] for widget in DEFAULT_WIDGETS]
    assert names == [
        *("rail", "clock", "claude", "player", "mute"),
        *("macro-mic", "macro-awake", "macro-screenshot", "github"),
    ]


def test_writing_down_the_name_that_it_has_changes_nothing(helper: Helper):
    helper.save(unnamed(CLOCK))
    helper.poll()
    helper.save(CLOCK)
    assert helper.poll() == []


def test_several_of_a_kind(helper: Helper):
    """The second one needs a name. Each keeps its own settings."""
    first = {**CLOCK, "settings": {"hours": 24}}
    second = {**CLOCK, "name": "Amsterdam é", "y": 234, "settings": {"hours": 12}}
    helper.save(unnamed(first), second)
    assert helper.connect() == [[CLOCK, {**CLOCK, "name": "Amsterdam é", "y": 234}]]
    assert helper.layout.widgets(("clock",)) == [first, second]


def test_filled_in_names_count_towards_what_fits(helper: Helper):
    """Without the name, this one would fit."""
    clock = {**unnamed(CLOCK), "extra": ""}
    shortest = {"rotation": 0, "show_fps": False, "widgets": [clock]}
    rest = len(encode_json({"topic": "layout", **shortest})) - HEADER_LEN
    helper.save({**clock, "extra": "x" * (MAX_JSON_LEN - rest)})
    assert helper.poll() == []


def test_settings_stay_on_the_mac(helper: Helper):
    """They can be anything, and don't count towards what fits in a message."""
    clock = {**CLOCK, "settings": {"zones": ["UTC"], "command": "x" * MAX_JSON_LEN}}
    helper.save(clock, MUTE)
    assert helper.connect() == [[CLOCK, MUTE]]
    assert helper.layout.widgets(("clock", "weather")) == [clock]


def test_file_changes_while_running(helper: Helper):
    helper.connect()
    helper.save(CLOCK)
    assert helper.poll() == [[CLOCK]]
    assert helper.poll() == []

    moved = {**CLOCK, "x": 25}  # the file stays as long as it was
    helper.save(moved)
    assert helper.poll() == [[moved]]

    helper.file.unlink()
    assert helper.poll() == [DEFAULT_WIDGETS]


def test_file_is_checked_every_poll_s(helper: Helper):
    helper.connect()
    helper.poll()
    helper.save(CLOCK)
    assert not helper.layout.poll(helper.now + POLL_S / 2)
    assert helper.poll() == [[CLOCK]]


def widgets(*widgets: object) -> bytes:
    return json.dumps({"widgets": widgets}).encode()


BROKEN = {
    "empty file": (b"", "not valid JSON"),
    "half a file": (widgets(CLOCK)[:-9], "not valid JSON"),
    "not text": (b"\xff\x00\xff", "not valid JSON"),
    "only a list": (json.dumps([CLOCK]).encode(), 'no list of "widgets"'),
    "widgets isn't a list": (b'{"widgets": {}}', 'no list of "widgets"'),
    "not a widget": (widgets("clock"), "not a widget"),
    "no type": (widgets({"x": 0, "y": 0, "w": 9, "h": 9}), "not a widget"),
    "no position": (widgets({"type": "clock", "w": 252, "h": 182}), "not a widget"),
    "half a pixel": (widgets({**CLOCK, "x": 24.5}), "not a widget"),
    "true isn't a pixel": (widgets({**CLOCK, "x": True}), "not a widget"),
    "id isn't text": (widgets({**CLOCK, "id": 1}), "not a widget"),
    "a list in a widget": (widgets({**CLOCK, "extra": [[]]}), "clock has a field that isn't"),
    "not a number": (widgets({**CLOCK, "extra": float("nan")}), "clock has a field that isn't"),
    "settings aren't an object": (widgets({**CLOCK, "settings": 1}), "settings of clock"),
    "nested too deeply": (b"[" * 100_000, "not valid JSON"),
    "too long for the board": (widgets({**CLOCK, "extra": "x" * MAX_JSON_LEN}), "too long"),
    "off the left": (widgets({**CLOCK, "x": -1}), "clock isn't completely on the screen"),
    "off the top": (widgets({**CLOCK, "y": -1}), "clock isn't completely on the screen"),
    "off the right": (widgets({**CLOCK, "x": 469}), "clock isn't completely on the screen"),
    "off the bottom": (widgets({**CLOCK, "y": 539}), "clock isn't completely on the screen"),
    "turned by a bit": (b'{"widgets": [], "rotation": 45}', "the rotation has to be"),
    "turned all the way": (b'{"widgets": [], "rotation": 360}', "the rotation has to be"),
    "rotation isn't a number": (b'{"widgets": [], "rotation": false}', "not false"),
    "fps counter isn't on or off": (b'{"widgets": [], "show_fps": 1}', "true or false, not 1"),
    "no size": (widgets({**CLOCK, "w": 0}), "clock isn't completely on the screen"),
    "overlap": (widgets(CLOCK, {**MUTE, "x": 275, "y": 205}), "clock and mute overlap"),
    "one inside another": (widgets(CLOCK, {**MUTE, "x": 60, "y": 60}), "clock and mute overlap"),
    "overlap on another page": (
        widgets({**CLOCK, "page": 1}, {**MUTE, **PLACE, "page": 1}),
        "clock and mute overlap",
    ),
    "overlap on the first page": (widgets(CLOCK, {**MUTE, **PLACE, "page": 0}), "overlap"),
    "before the first page": (widgets({**CLOCK, "page": -1}), "a page has to be 0 to 9, not -1"),
    "too many pages": (widgets({**CLOCK, "page": 10}), "a page has to be 0 to 9, not 10"),
    "page isn't a number": (widgets({**CLOCK, "page": True}), "a page has to be 0 to 9, not true"),
    "name isn't text": (widgets({**CLOCK, "name": 1}), "name of a widget has to be text, not 1"),
    "name is null": (widgets({**CLOCK, "name": None}), "name of a widget has to be text, not null"),
    "same name": (
        widgets({**CLOCK, "name": "é"}, {**MUTE, "name": "é"}),
        'two widgets are named "é": give one of them another "name"',
    ),
    "two without a name": (
        widgets(
            {"type": "macro", "id": "mic", "x": 24, "y": 24, "w": 112, "h": 112},
            {"type": "macro", "id": "mic", "x": 164, "y": 24, "w": 112, "h": 112},
        ),
        'two widgets are named "macro-mic"',
    ),
    "named like one without a name": (
        widgets({"type": "clock", "x": 24, "y": 24, "w": 252, "h": 182}, {**MUTE, "name": "clock"}),
        'two widgets are named "clock"',
    ),
    "named ones overlap": (
        widgets({**CLOCK, "name": "left"}, {**CLOCK, "name": "right"}),
        "left and right overlap",
    ),
}


@pytest.mark.parametrize(("content", "reason"), BROKEN.values(), ids=BROKEN.keys())
def test_broken_file(helper: Helper, caplog: pytest.LogCaptureFixture, content, reason):
    helper.file.write_bytes(content)
    assert helper.connect() == [DEFAULT_WIDGETS]  # there is no good one yet

    helper.save(CLOCK)
    assert helper.poll() == [[CLOCK]]
    caplog.clear()
    helper.file.write_bytes(content)
    assert helper.poll() == []
    assert helper.poll() == []
    assert helper.connect() == [[CLOCK]]  # the last good one
    assert len(caplog.records) == 1  # it says why, once
    assert reason in caplog.text

    helper.save(MUTE)
    assert helper.poll() == [[MUTE]]


def test_file_that_cant_be_read(helper: Helper, caplog: pytest.LogCaptureFixture):
    helper.file.mkdir()
    assert helper.connect() == [DEFAULT_WIDGETS]
    assert "can't read it" in caplog.text


@pytest.fixture
def main_loop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Runs the helper's main loop with layouts that are saved one after the other, each once the
    board has the one before. Returns who got what, in order."""

    def run(*layouts: list[dict]) -> list[tuple]:
        file = tmp_path / "layout.json"
        to_save = list(layouts)
        events = []

        def save_next() -> None:
            file.write_text(json.dumps({"widgets": to_save.pop(0)}))

        class Recorder(Provider):
            def on_settings(self, widgets):
                events.append((self.name, "settings", widgets))

            def on_connect(self, board):
                events.append((self.name, "connect"))

        class Clock(Recorder):
            name = "clock"
            widgets = ("clock",)

        class Volume(Recorder):
            name = "volume"
            widgets = ("rail", "mute")

        class FakeLink:
            connected = False

            def __init__(self, port):
                self.loops = 0

            def connect(self):
                self.connected = True
                return True

            def send(self, topic, **fields):
                events.append((topic, fields.get("widgets")))

            def receive(self):
                self.loops += 1
                sent = [event for event in events if event[0] == "layout"]
                if len(sent) == len(layouts) - len(to_save):
                    if not to_save:
                        raise KeyboardInterrupt
                    save_next()
                assert self.loops < 1000, "the board didn't get the last layout"
                if self.loops == 1:
                    return [{"action": "firmware.status", "hash": "abc"}]
                return []

        class FakeLock:
            def update(self, connected):
                events.append(("connected", connected))

            def firmware(self, digest):
                events.append(("firmware", digest))

        save_next()
        monkeypatch.setattr(app, "Layout", lambda: Layout(file))
        monkeypatch.setattr(app, "Link", FakeLink)
        monkeypatch.setattr(app, "ConnectedLock", FakeLock)
        monkeypatch.setattr(app, "ChoicesFile", lambda: ChoicesFile(tmp_path / "choices.json"))
        monkeypatch.setattr(app, "ALL", [Clock, Volume])
        with pytest.raises(KeyboardInterrupt):
            app.run(None)
        return events

    return run


def test_main_loop(main_loop):
    """When the helper starts, when a widget is removed, and when it's added again."""
    clock = {**CLOCK, "settings": {"hours": 24}}
    assert main_loop([clock, MUTE], [MUTE], [clock, MUTE]) == [
        ("clock", "settings", [clock]),
        ("volume", "settings", [MUTE]),
        ("layout", [CLOCK, MUTE]),
        ("connected", True),
        ("firmware.status", None),
        ("clock", "connect"),
        ("volume", "connect"),
        ("firmware", "abc"),
        ("backdrop.color", None),  # nobody has art, and it's only sent again when that changes
        ("clock", "settings", []),
        ("volume", "settings", [MUTE]),
        ("layout", [MUTE]),
        ("clock", "settings", [clock]),
        ("volume", "settings", [MUTE]),
        ("layout", [CLOCK, MUTE]),
        ("clock", "connect"),  # only the one that the new widget belongs to
    ]


RAIL = {"type": "rail", "name": "rail", "x": 584, "y": 24, "w": 112, "h": 532}
CLOCK_2 = {**CLOCK, "name": "clock-2", "y": 234}


@pytest.mark.parametrize(
    ("before", "after", "resent"),
    [
        ([CLOCK], [{**CLOCK, "x": 164}], []),  # moved
        ([CLOCK], [{**CLOCK, "settings": {"hours": 24}}], []),
        ([CLOCK, MUTE], [MUTE, CLOCK], []),
        ([CLOCK], [CLOCK, {**MUTE, "type": "weather"}], []),  # nobody's
        ([CLOCK, MUTE], [CLOCK, MUTE, RAIL], ["volume"]),  # the second one of the same provider
        ([CLOCK], [CLOCK, MUTE, RAIL], ["volume"]),  # two at once: resent once
        ([CLOCK], [MUTE], ["volume"]),  # swapped
        ([CLOCK], [CLOCK, CLOCK_2], ["clock"]),  # another one of the same kind
        ([CLOCK, CLOCK_2], [CLOCK_2], []),
        ([CLOCK], [{**CLOCK, "name": "clock-2"}], ["clock"]),  # a new one for the board
        ([CLOCK], [{**MUTE, "name": "clock"}], ["volume"]),  # another kind with the same name
        ([], [CLOCK, MUTE], ["clock", "volume"]),
    ],
)
def test_what_is_resent_when_the_layout_changes(main_loop, before, after, resent):
    connects = [event[0] for event in main_loop(before, after) if event[1] == "connect"]
    assert connects == ["clock", "volume", *resent]  # both when the board connects


def test_widgets_are_told_apart_by_id(helper: Helper):
    mic = {**MUTE, "type": "macro", "id": "mic", "name": "button"}
    helper.save(mic)
    helper.poll()
    helper.save({**mic, "id": "lock"})
    helper.poll()
    assert helper.layout.has_added(("macro",))
    assert not helper.layout.has_added(("clock", "mute"))


def test_every_widget_belongs_to_one_provider():
    """Or it would stay empty after it's added, or get two answers to an action. Which widgets the
    board has is in widgets/*/widget.c: each says its `type` there."""
    owned = [widget for provider in app.ALL for widget in provider.widgets]
    sources = "".join(file.read_text() for file in WIDGETS.glob("*/widget.c"))
    on_the_board = set(re.findall(r'^ *\.type = "(\w+)",$', sources, re.MULTILINE))
    assert on_the_board
    assert sorted(owned) == sorted(on_the_board)
