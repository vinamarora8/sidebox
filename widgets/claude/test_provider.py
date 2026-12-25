import logging
from datetime import UTC, datetime, timedelta

import pytest

from widgets.claude import provider as claude
from widgets.claude.provider import UNKNOWN, Claude, Usage, usage_message

NOW = datetime(2026, 12, 16, 12, tzinfo=UTC)
USAGE = Usage(
    percent_left={"session": 58, "weekly": 100},
    resets_at={"session": NOW + timedelta(hours=2)},  # of 5
)
LEFT = {
    "session": 58,
    "weekly": 100,
    "fable": None,
    "pace": {"session": 40, "weekly": None, "fable": None},
}
USED = {
    "session": 42,
    "weekly": 0,
    "fable": None,
    "pace": {"session": 60, "weekly": None, "fable": None},
}


class Clock(datetime):
    @classmethod
    def now(cls, tz=None) -> datetime:
        return NOW


class Board:
    """Stands in for Link: remembers which widget it was sent what."""

    connected = False  # so that the provider doesn't ask Claude Code

    def __init__(self) -> None:
        self.sent: list[tuple] = []

    def send(self, topic: str, widget: str, **fields) -> None:
        assert topic == "claude.usage"
        self.sent.append((widget, fields))


@pytest.fixture
def provider(monkeypatch) -> Claude:
    monkeypatch.setattr(claude, "datetime", Clock)  # or the pace would move
    provider = Claude()
    provider.usage.value = USAGE
    return provider


def widget(name: str, **settings) -> dict:
    return {"type": "claude", "name": name, "settings": settings}


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        ({}, LEFT),
        ({"show_used": False}, LEFT),
        ({"show_used": True}, USED),
        ({"show_used": "yes"}, LEFT),  # like the editor shows it
    ],
)
def test_left_or_used(settings, expected):
    assert usage_message(USAGE, NOW, settings) == expected


def test_unknown_is_unknown_either_way():
    assert usage_message(UNKNOWN, NOW, {"show_used": True}) == usage_message(UNKNOWN, NOW, {})


def test_widget_without_settings(provider):
    board = Board()
    provider.on_settings([{"type": "claude", "name": "claude"}])
    provider.on_connect(board)
    assert board.sent == [("claude", LEFT)]


def test_turning_it_on_shows_right_away(provider):
    board = Board()
    provider.on_settings([widget("claude")])
    provider.on_connect(board)
    provider.tick(board, 0)
    provider.on_settings([widget("claude", show_used=True)])
    provider.tick(board, 1)
    provider.tick(board, 2)
    assert board.sent == [("claude", LEFT), ("claude", USED)]


def test_each_widget_has_its_own(provider):
    board = Board()
    provider.on_settings([widget("claude"), widget("claude-2", show_used=True)])
    provider.on_connect(board)
    assert board.sent == [("claude", LEFT), ("claude-2", USED)]


def test_reconnecting_sends_everything_again(provider):
    board = Board()
    provider.on_settings([widget("claude")])
    provider.on_connect(board)
    provider.on_connect(board)
    assert board.sent == 2 * [("claude", LEFT)]


def test_new_widget_with_the_name_of_one_that_left(provider):
    board = Board()
    provider.on_settings([widget("claude")])
    provider.on_connect(board)
    provider.on_settings([])
    provider.tick(board, 0)
    provider.on_settings([widget("claude")])
    provider.tick(board, 1)
    assert board.sent == 2 * [("claude", LEFT)]


def test_one_fetch_for_all_widgets(monkeypatch, caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.INFO)
    fetches = []

    def fetch() -> Usage:
        fetches.append(1)
        return USAGE

    monkeypatch.setattr(claude, "fetch_usage", fetch)
    monkeypatch.setattr(claude, "datetime", Clock)
    provider, board = Claude(), Board()
    board.connected = True
    provider.on_settings([widget("claude"), widget("claude-2", show_used=True)])
    provider.tick(board, 0)
    provider.usage.running.result()
    board.sent.clear()
    provider.tick(board, 1)
    provider.tick(board, 2)
    assert fetches == [1]
    assert board.sent == [("claude", LEFT), ("claude-2", USED)]
    assert [record.message for record in caplog.records] == [
        "percent left: {'session': 58, 'weekly': 100}"
    ]
