"""GitHub notifications: how many are unread, and how many are read but not done.

Topic: github.notifications. Action: github.open, which opens them in the browser.

The numbers come from GitHub's API through its command line tool, `gh`. It uses its own login, so no
credentials pass through here. Needs `gh auth login`.
"""

import json
import logging
import os
import re
import shutil
import subprocess
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass

from sidebox_host.link import Link
from sidebox_host.providers.base import Provider

POLL_S = 60.0  # what GitHub asks for, in its X-Poll-Interval header
KEEP_S = 10 * 60.0  # how long the last numbers stay up while fetching fails
TIMEOUT_S = 30.0  # it normally takes well under 1s

# The login item runs with a minimal PATH, so also look where Homebrew installs it
GH_PATH = os.pathsep.join([os.environ.get("PATH", ""), "/opt/homebrew/bin", "/usr/local/bin"])

UNREAD = "notifications?"
INBOX = "notifications?all=true&is_done=false&"  # without is_done, the done ones are in it too
WEB_PAGE = "https://github.com/notifications"

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Notifications:
    """The fields of github.notifications. None: we don't know."""

    unread: int | None = None
    read: int | None = None


UNKNOWN = Notifications()


class FetchError(Exception):
    """Couldn't get the notifications (logged out, offline, ...)."""


def fetch_notifications() -> Notifications:
    """Ask GitHub for the current numbers. Takes a while, so it runs on a worker thread."""
    unread = fetch_count(UNREAD)
    inbox = fetch_count(INBOX)
    # One can get read in between the two requests
    return Notifications(unread=unread, read=max(inbox - unread, 0))


def fetch_count(query: str) -> int:
    """How many notifications there are, without fetching them all: with one per page, it's the
    number of pages."""
    gh = shutil.which("gh", path=GH_PATH)
    if gh is None:
        raise FetchError("GitHub's command line tool (gh) isn't installed")
    try:
        result = subprocess.run(
            [gh, "api", "--include", f"{query}per_page=1"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise FetchError(f"gh didn't run: {e}") from e
    if result.returncode != 0:
        raise FetchError(result.stderr.strip())
    try:
        return parse_count(result.stdout)
    except ValueError as e:
        raise FetchError(f"can't read GitHub's answer: {e}") from e


def parse_count(response: str) -> int:
    """The number of pages, from a response with its headers."""
    headers, _, body = response.replace("\r\n", "\n").partition("\n\n")
    last_page = re.search(r'^link:.*[?&]page=(\d+)[^>]*>; rel="last"', headers, re.I | re.M)
    if last_page:
        return int(last_page[1])
    return len(json.loads(body))  # everything fits on one page: there's one, or none


class GitHub(Provider):
    name = "github"

    def __init__(self) -> None:
        self.notifications = UNKNOWN
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.fetch: Future[Notifications] | None = None  # the one in progress
        self.next_poll = 0.0
        self.expires = 0.0  # when to stop showing `notifications`, unless a fetch succeeds
        self.last_error = ""

    def on_connect(self, board: Link) -> None:
        self.send(board)

    def tick(self, board: Link, now: float) -> None:
        if self.fetch is None:
            if board.connected and now >= self.next_poll:
                self.fetch = self.worker.submit(fetch_notifications)
        elif self.fetch.done():
            fetch, self.fetch = self.fetch, None
            self.next_poll = now + POLL_S
            notifications = self.result(fetch, now)
            if notifications != self.notifications:
                self.notifications = notifications
                self.send(board)

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        if action != "github.open":
            log.warning("ignoring bad action %s", msg)
            return
        log.info("%s", msg)
        subprocess.Popen(["/usr/bin/open", WEB_PAGE])  # without waiting for the browser

    def result(self, fetch: Future[Notifications], now: float) -> Notifications:
        """The fetched numbers, or if that failed, the last ones for up to KEEP_S."""
        try:
            notifications = fetch.result()
        except FetchError as e:
            if str(e) != self.last_error:  # say it once, not every POLL_S
                log.warning("could not fetch GitHub notifications: %s", e)
            self.last_error = str(e)
            return self.notifications if now < self.expires else UNKNOWN
        self.last_error = ""
        self.expires = now + KEEP_S
        return notifications

    def send(self, board: Link) -> None:
        board.send("github.notifications", **asdict(self.notifications))
