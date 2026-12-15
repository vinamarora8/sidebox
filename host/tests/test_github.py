import json
from pathlib import Path

import pytest
from sidebox_host.providers import github
from sidebox_host.providers.github import (
    SETTINGS_POLL_S,
    GitHub,
    Notifications,
    fetch_notifications,
    parse_count,
)

API = "https://api.github.com/notifications?all=true&is_done=false&per_page=1"
ONE = '[{"id": "1", "unread": true}]'


def response(body: str, *headers: str) -> str:
    """What `gh api --include` prints: CRLF after the headers, but not in the status line."""
    return "HTTP/2.0 200 OK\n" + "".join(f"{h}\r\n" for h in headers) + "\r\n" + body


def test_count_is_the_last_page():
    link = f'Link: <{API}&page=2>; rel="next", <{API}&page=46>; rel="last"'
    assert parse_count(response(ONE, "Etag: 1", link, "X-Poll-Interval: 60")) == 46


@pytest.mark.parametrize(("body", "count"), [("[]", 0), (ONE, 1)])
def test_count_without_more_pages(body, count):
    assert parse_count(response(body, "Etag: 1")) == count


def test_answer_that_is_not_json():
    with pytest.raises(ValueError):
        parse_count(response("<html>"))


@pytest.mark.parametrize(
    ("unread", "inbox", "expected"),
    [(2, 8, Notifications(2, 6)), (0, 0, Notifications(0, 0)), (3, 2, Notifications(3, 0))],
)
def test_read_is_what_is_left_of_the_inbox(monkeypatch, unread, inbox, expected):
    counts = {github.UNREAD: unread, github.INBOX: inbox}
    monkeypatch.setattr(github, "fetch_count", counts.__getitem__)
    assert fetch_notifications() == expected


class Board:
    """Stands in for Link: remembers the numbers it was sent."""

    connected = False  # so that the provider doesn't ask GitHub

    def __init__(self) -> None:
        self.sent: list[tuple] = []

    def send(self, topic: str, unread: int | None, read: int | None) -> None:
        assert topic == "github.notifications"
        self.sent.append((unread, read))


class Helper:
    """Runs the provider like the helper's main loop does, with a layout file of its own."""

    def __init__(self, file: Path) -> None:
        self.file = file
        self.github = GitHub(file)
        self.github.notifications = Notifications(2, 6)
        self.board = Board()
        self.now = 0.0

    def save(self, **settings) -> None:
        place = {"type": "github", "x": 584, "y": 584, "w": 112, "h": 112}
        self.file.write_text(json.dumps({"widgets": [place | settings]}))

    def connect(self) -> list[tuple]:
        self.board.sent.clear()
        self.github.on_connect(self.board)
        return self.board.sent

    def poll(self) -> list[tuple]:
        """What is sent at the next poll."""
        self.board.sent.clear()
        self.now += SETTINGS_POLL_S
        self.github.tick(self.board, self.now)
        return self.board.sent


@pytest.fixture
def helper(tmp_path: Path) -> Helper:
    return Helper(tmp_path / "layout.json")


def test_both_badges_without_settings(helper: Helper):
    assert helper.connect() == [(2, 6)]
    helper.save()
    assert helper.poll() == []


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        ({"show_unread": True, "show_read": True}, (2, 6)),
        ({"show_read": False}, (2, None)),
        ({"show_unread": False}, (None, 6)),
        ({"show_unread": False, "show_read": False}, (None, None)),
    ],
)
def test_badges_that_are_turned_off(helper: Helper, settings, expected):
    helper.save(**settings)
    assert helper.connect() == [expected]
    assert helper.poll() == []


def test_turning_a_badge_off_and_on(helper: Helper):
    helper.connect()
    helper.save(show_read=False)
    assert helper.poll() == [(2, None)]
    helper.github.notifications = Notifications(2, 7)  # nobody can see that
    assert helper.poll() == []
    helper.save(show_read=True)
    assert helper.poll() == [(2, 7)]


def test_mistake_in_the_layout_file_keeps_the_settings(helper: Helper):
    helper.save(show_read=False)
    assert helper.connect() == [(2, None)]
    helper.file.write_text("{")
    assert helper.poll() == []
    assert helper.connect() == [(2, None)]
