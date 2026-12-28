import pytest

from widgets.timer import provider as timer
from widgets.timer.provider import Timer

IDLE, DONE = (None, None), (0, 0)


class Mac:
    """The provider with a clock that only moves when it's told to, and the board: it remembers the
    (minutes, percent) that each timer shows."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.now = 1000.0
        self.sounds = 0
        self.shown: dict[str, tuple] = {}
        self.messages = 0
        self.provider = Timer()
        monkeypatch.setattr(timer, "seconds", lambda: self.now)
        monkeypatch.setattr(timer, "play_sound", self.play_sound)

    def play_sound(self) -> None:
        self.sounds += 1

    def send(self, topic: str, widget: str, minutes: int | None, percent: int | None) -> None:
        assert topic == "timer.state"
        self.shown[widget] = (minutes, percent)
        self.messages += 1

    def set_layout(self, **lengths: str | None) -> None:
        """Timers by name, with what's in their settings. None: they have no settings."""
        self.provider.on_settings(
            [
                {"type": "timer", "name": name}
                | ({"settings": {"minutes": length}} if length else {})
                for name, length in lengths.items()
            ]
        )

    def tap(self, name: str) -> None:
        self.provider.on_action(self, "timer.toggle", {"action": "timer.toggle", "widget": name})

    def wait(self, minutes: float) -> None:
        self.now += minutes * 60
        self.provider.tick(self, 0)


@pytest.fixture
def mac(monkeypatch: pytest.MonkeyPatch) -> Mac:
    return Mac(monkeypatch)


def test_from_start_to_end(mac):
    mac.set_layout(a=None)
    mac.provider.on_connect(mac)
    assert mac.shown == {"a": IDLE}
    mac.tap("a")
    assert mac.shown == {"a": (25, 100)}
    mac.wait(14.9)
    assert mac.shown == {"a": (11, 41)}
    mac.wait(10)
    assert (mac.shown, mac.sounds) == ({"a": (1, 1)}, 0)
    mac.wait(0.2)
    mac.wait(60)
    assert (mac.shown, mac.sounds) == ({"a": DONE}, 1)
    mac.tap("a")
    assert mac.shown == {"a": IDLE}


def test_stopped_timer_makes_no_sound(mac):
    mac.set_layout(a=None)
    mac.tap("a")
    mac.wait(5)
    mac.tap("a")
    mac.wait(30)
    assert (mac.shown, mac.sounds) == ({"a": IDLE}, 0)


def test_timers_have_their_own_length(mac):
    mac.set_layout(a="5", b="60", c=None)
    mac.tap("a")
    mac.wait(3)
    mac.tap("b")
    mac.wait(3)
    assert (mac.shown, mac.sounds) == ({"a": DONE, "b": (57, 95), "c": IDLE}, 1)


@pytest.mark.parametrize("minutes", ["7", "soon", 45, ["5"]])
def test_length_that_it_does_not_have(mac, minutes):
    mac.set_layout(a=minutes)
    mac.tap("a")
    assert mac.shown == {"a": (25, 100)}


def test_new_length_is_for_the_next_start(mac):
    mac.set_layout(a="5")
    mac.tap("a")
    mac.set_layout(a="45")
    mac.wait(1)
    assert mac.shown == {"a": (4, 80)}
    mac.tap("a")
    mac.tap("a")
    assert mac.shown == {"a": (45, 100)}


def test_removing_a_timer_stops_it(mac):
    """Also if a new one gets its name."""
    mac.set_layout(a="5", b="5")
    mac.tap("a")
    mac.tap("b")
    mac.set_layout(b="5")
    mac.tap("a")  # was still on its way
    mac.shown.clear()
    mac.set_layout(a="5", b="5")
    mac.wait(6)
    assert (mac.shown, mac.sounds) == ({"a": IDLE, "b": DONE}, 1)


def test_reconnecting_shows_the_same_again(mac):
    mac.set_layout(a=None, b="5")
    mac.tap("a")
    mac.tap("b")
    mac.wait(10)
    before = dict(mac.shown)
    mac.shown.clear()
    mac.provider.on_connect(mac)
    assert (mac.shown, mac.sounds) == (before, 1)


def test_only_sends_what_changed(mac):
    mac.set_layout(a=None)
    mac.tap("a")
    for _ in range(50):
        mac.wait(0.02 / 60)
    assert mac.messages == 1
