import pytest
from sidebox_host.providers import github
from sidebox_host.providers.github import (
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
    """Stands in for Link: remembers which widget it was sent which numbers."""

    connected = False  # so that the provider doesn't ask GitHub

    def __init__(self) -> None:
        self.sent: list[tuple] = []

    def send(self, topic: str, widget: str, unread: int | None, read: int | None) -> None:
        assert topic == "github.notifications"
        self.sent.append((widget, unread, read))


def button(name: str, **settings: bool) -> dict:
    return {"type": "github", "name": name, "settings": settings}


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        ({}, (2, 6)),
        ({"show_unread": True, "show_read": True}, (2, 6)),
        ({"show_read": False}, (2, None)),
        ({"show_unread": False}, (None, 6)),
        ({"show_unread": False, "show_read": False}, (None, None)),
    ],
)
def test_badges_that_are_turned_off(settings, expected):
    provider, board = GitHub(), Board()
    provider.notifications = Notifications(2, 6)
    provider.on_settings([button("github", **settings)])
    provider.on_connect(board)
    provider.tick(board, 0)
    assert board.sent == [("github", *expected)]


def test_button_without_settings():
    provider, board = GitHub(), Board()
    provider.notifications = Notifications(2, 6)
    provider.on_settings([{"type": "github", "name": "github"}])
    provider.on_connect(board)
    assert board.sent == [("github", 2, 6)]


def test_no_button():
    provider, board = GitHub(), Board()
    provider.on_settings([])
    provider.on_connect(board)
    provider.tick(board, 0)
    assert board.sent == []


def test_turning_a_badge_off_and_on():
    provider, board = GitHub(), Board()
    provider.notifications = Notifications(2, 6)
    provider.on_settings([button("github")])
    provider.on_connect(board)
    provider.on_settings([button("github", show_read=False)])
    provider.tick(board, 0)
    provider.notifications = Notifications(2, 7)  # nobody can see that
    provider.tick(board, 1)
    provider.on_settings([button("github", show_read=True)])
    provider.tick(board, 2)
    assert board.sent == [("github", 2, 6), ("github", 2, None), ("github", 2, 7)]


def test_each_button_has_its_own_badges():
    provider, board = GitHub(), Board()
    provider.notifications = Notifications(2, 6)
    provider.on_settings([button("github-2", show_unread=False), button("github", show_read=False)])
    provider.on_connect(board)
    assert board.sent == [("github-2", None, 6), ("github", 2, None)]

    board.sent.clear()
    provider.notifications = Notifications(3, 6)  # only one of them shows that
    provider.tick(board, 0)
    assert board.sent == [("github", 3, None)]


def test_reconnecting_sends_everything_again():
    provider, board = GitHub(), Board()
    provider.on_settings([button("github"), button("github-2")])
    provider.on_connect(board)
    provider.tick(board, 0)
    provider.on_connect(board)
    assert board.sent == 2 * [("github", None, None), ("github-2", None, None)]


def test_new_button_with_the_name_of_one_that_left():
    """It's empty, even if it should show just what the old one did."""
    provider, board = GitHub(), Board()
    provider.notifications = Notifications(2, 6)
    provider.on_settings([button("github"), button("github-2")])
    provider.on_connect(board)
    provider.on_settings([button("github")])
    provider.tick(board, 0)
    board.sent.clear()
    provider.on_settings([button("github"), button("github-2")])
    provider.tick(board, 1)
    assert board.sent == [("github-2", 2, 6)]


def test_one_fetch_for_all_buttons(monkeypatch):
    fetches = []

    def fetch() -> Notifications:
        fetches.append(1)
        return Notifications(2, 6)

    monkeypatch.setattr(github, "fetch_notifications", fetch)
    provider, board = GitHub(), Board()
    board.connected = True
    provider.on_settings([button("github"), button("github-2", show_read=False)])
    provider.tick(board, 0)
    provider.fetch.result()
    board.sent.clear()
    provider.tick(board, 1)
    provider.tick(board, 2)
    assert fetches == [1]
    assert board.sent == [("github", 2, 6), ("github-2", 2, None)]
