"""The layout: what the board and the providers get for each state of the layout file."""

import json
from pathlib import Path

import pytest
from sidebox_host import app
from sidebox_host.choices import ChoicesFile
from sidebox_host.layout import POLL_S, Layout
from sidebox_host.layout_file import DEFAULT
from sidebox_host.protocol import HEADER_LEN, MAX_JSON_LEN, encode_json
from sidebox_host.providers import Provider

DEFAULT_WIDGETS = json.loads(DEFAULT.read_text())["widgets"]

CLOCK = {"type": "clock", "x": 24, "y": 24, "w": 252, "h": 182}
MUTE = {"type": "mute", "x": 584, "y": 584, "w": 112, "h": 112}


class Board:
    """Stands in for Link: remembers the layouts it was sent."""

    def __init__(self) -> None:
        self.layouts: list[list[dict]] = []
        self.rotations: list[int] = []

    def send(self, topic: str, **fields) -> None:
        assert topic == "layout"
        self.layouts.append(fields["widgets"])
        self.rotations.append(fields["rotation"])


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
    left = {"type": "clock", "x": 0, "y": 0, "w": 360, "h": 720}
    right = {"type": "claude", "x": 360, "y": 0, "w": 360, "h": 720}
    helper.save(left, right)
    assert helper.connect() == [[left, right]]


def test_longest_layout_the_board_takes(helper: Helper):
    shortest = {"rotation": 0, "widgets": [{**CLOCK, "extra": ""}]}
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


def test_what_only_the_board_knows_is_passed_on(helper: Helper):
    widget = {**MUTE, "type": "macro", "id": "new", "icon": "new", "from": "a newer app"}
    helper.save({**CLOCK, "type": "weather"}, widget)
    assert helper.connect() == [[{**CLOCK, "type": "weather"}, widget]]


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
    "too long for the board": (widgets({**CLOCK, "extra": "x" * 4096}), "too long"),
    "off the left": (widgets({**CLOCK, "x": -1}), "clock isn't completely on the screen"),
    "off the top": (widgets({**CLOCK, "y": -1}), "clock isn't completely on the screen"),
    "off the right": (widgets({**CLOCK, "x": 469}), "clock isn't completely on the screen"),
    "off the bottom": (widgets({**CLOCK, "y": 539}), "clock isn't completely on the screen"),
    "turned by a bit": (b'{"widgets": [], "rotation": 45}', "the rotation has to be"),
    "turned all the way": (b'{"widgets": [], "rotation": 360}', "the rotation has to be"),
    "rotation isn't a number": (b'{"widgets": [], "rotation": false}', "not false"),
    "no size": (widgets({**CLOCK, "w": 0}), "clock isn't completely on the screen"),
    "overlap": (widgets(CLOCK, {**MUTE, "x": 275, "y": 205}), "clock and mute overlap"),
    "one inside another": (widgets(CLOCK, {**MUTE, "x": 60, "y": 60}), "clock and mute overlap"),
    "twice": (
        widgets({**MUTE, "type": "macro", "id": "mic"}, {**CLOCK, "type": "macro", "id": "mic"}),
        "macro mic is in it twice",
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


def test_main_loop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Who gets what, and in which order: when the helper starts, and when the file changes."""
    file, choices = tmp_path / "layout.json", tmp_path / "choices.json"
    clock = {**CLOCK, "settings": {"hours": 24}}
    offered = {"clock": [{"value": "nl", "label": "Delft"}]}
    events = []

    class Clock(Provider):
        widgets = ("clock",)
        choices = offered

        def on_settings(self, widgets):
            events.append(("settings", widgets))

        def on_connect(self, board):
            events.append(("connect",))

    class FakeLink:
        connected = False

        def __init__(self, port):
            self.loops = 0

        def connect(self):
            self.connected = True
            return True

        def send(self, topic, **fields):
            events.append((topic, fields["widgets"]))

        def receive(self):
            self.loops += 1
            if self.loops == 1:
                file.write_text(json.dumps({"widgets": [MUTE]}))
            elif len(events) >= 5 or self.loops > 1000:
                raise KeyboardInterrupt
            return []

    class FakeLock:
        def update(self, connected):
            pass

    file.write_text(json.dumps({"widgets": [clock, MUTE]}))
    monkeypatch.setattr(app, "Layout", lambda: Layout(file))
    monkeypatch.setattr(app, "Link", FakeLink)
    monkeypatch.setattr(app, "ConnectedLock", FakeLock)
    monkeypatch.setattr(app, "ChoicesFile", lambda: ChoicesFile(choices))
    monkeypatch.setattr(app, "ALL", [Clock])
    with pytest.raises(KeyboardInterrupt):
        app.run(None)
    assert events == [
        ("settings", [clock]),
        ("layout", [CLOCK, MUTE]),
        ("connect",),
        ("settings", []),
        ("layout", [MUTE]),
    ]
    assert json.loads(choices.read_text()) == offered
