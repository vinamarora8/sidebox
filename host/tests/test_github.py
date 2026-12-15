import pytest
from sidebox_host.providers import github
from sidebox_host.providers.github import Notifications, fetch_notifications, parse_count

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
