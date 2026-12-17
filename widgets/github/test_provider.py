import pytest

from widgets.github import provider as github
from widgets.github.provider import (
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
    """Stands in for Link: remembers which widget it was sent which badges."""

    connected = False  # so that the provider doesn't ask GitHub

    def __init__(self) -> None:
        self.sent: list[tuple] = []

    def send(self, topic: str, widget: str, **badges) -> None:
        assert topic == "github.notifications"
        self.colors = (badges["top_color"], badges["bottom_color"])
        self.sent.append((widget, badges["top"], badges["bottom"]))


def button(name: str, **settings) -> dict:
    return {"type": "github", "name": name, "settings": settings}


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        ({}, (2, 6)),
        ({"top_shows": "all"}, (8, 6)),
        ({"top_shows": "read"}, (6, 6)),
        ({"bottom_shows": "all"}, (2, 8)),
        ({"bottom_shows": "unread"}, (2, 2)),
        ({"top_shows": "read", "bottom_shows": "unread"}, (6, 2)),
        ({"top_shows": "off"}, (None, 6)),
        ({"top_shows": "off", "bottom_shows": "off"}, (None, None)),
        ({"top_shows": "done", "bottom_shows": ["all"]}, (2, 6)),  # by hand
    ],
)
def test_what_the_badges_count(settings, expected):
    provider, board = GitHub(), Board()
    provider.notifications = Notifications(2, 6)
    provider.on_settings([button("github", **settings)])
    provider.on_connect(board)
    provider.tick(board, 0)
    assert board.sent == [("github", *expected)]


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        ({}, ("red", "yellow")),
        ({"top_color": "blue"}, ("blue", "yellow")),
        ({"top_color": "pink", "bottom_color": "pink"}, ("pink", "pink")),
        ({"top_color": "mauve", "bottom_color": 3}, ("red", "yellow")),  # by hand
    ],
)
def test_colors(settings, expected):
    provider, board = GitHub(), Board()
    provider.on_settings([button("github", **settings)])
    provider.on_connect(board)
    assert board.colors == expected


def test_all_when_the_numbers_arent_known():
    provider, board = GitHub(), Board()
    provider.on_settings([button("github", top_shows="all")])
    provider.on_connect(board)
    assert board.sent == [("github", None, None)]


def test_choices_have_all_but_the_default():
    labels = {
        name: [each["label"] for each in offered]
        for name, offered in GitHub().choices["github"].items()
    }
    assert labels == {
        "top_shows": ["All", "Read", "Off"],
        "bottom_shows": ["All", "Unread", "Off"],
    }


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


def test_settings_that_change():
    provider, board = GitHub(), Board()
    provider.notifications = Notifications(2, 6)
    provider.on_settings([button("github")])
    provider.on_connect(board)
    provider.on_settings([button("github", bottom_shows="unread")])
    provider.tick(board, 0)
    provider.notifications = Notifications(2, 7)  # nobody can see that
    provider.tick(board, 1)
    provider.on_settings([button("github", bottom_shows="unread", top_color="green")])
    provider.tick(board, 2)
    assert board.sent == [("github", 2, 6), ("github", 2, 2), ("github", 2, 2)]
    assert board.colors == ("green", "yellow")


def test_each_button_has_its_own_badges():
    provider, board = GitHub(), Board()
    provider.notifications = Notifications(2, 6)
    only_read, only_unread = {"top_shows": "read"}, {"bottom_shows": "unread"}
    provider.on_settings([button("github-2", **only_read), button("github", **only_unread)])
    provider.on_connect(board)
    assert board.sent == [("github-2", 6, 6), ("github", 2, 2)]

    board.sent.clear()
    provider.notifications = Notifications(3, 6)  # only one of them shows that
    provider.tick(board, 0)
    assert board.sent == [("github", 3, 3)]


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
    provider.on_settings([button("github"), button("github-2", bottom_shows="unread")])
    provider.tick(board, 0)
    provider.fetch.result()
    board.sent.clear()
    provider.tick(board, 1)
    provider.tick(board, 2)
    assert fetches == [1]
    assert board.sent == [("github", 2, 6), ("github-2", 2, 2)]
