"""GitHub notifications: how many are unread, and how many are read but not done.

Topic: github.notifications, which each `github` widget gets with its own settings applied.
Action: github.open, which opens them in the browser.

The numbers come from GitHub's API through its command line tool, `gh`. It uses its own login, so no
credentials pass through here. Needs `gh auth login`.

What each of the two badges counts, and its color, are in the settings of a `github` widget.
"""

import json
import logging
import os
import re
import shutil
import subprocess
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass

from sidebox_host.choices import Choices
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

# What a badge can count, and what that's called in the Mac app
SHOWS = {"all": "All", "read": "Read", "unread": "Unread", "off": "Off"}
COLORS = ("red", "orange", "yellow", "green", "teal", "blue", "purple", "pink")
# These have no setting, and the Mac app has them from design.js
DEFAULTS = {
    "top_shows": "unread",
    "top_color": "red",
    "bottom_shows": "read",
    "bottom_color": "yellow",
}

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Notifications:
    """What's in the inbox. None: we don't know."""

    unread: int | None = None
    read: int | None = None

    def count(self, shows: str) -> int | None:
        """The number for a badge that `shows` one of SHOWS. None: there is no badge."""
        if shows == "off":
            return None
        if shows != "all":
            return getattr(self, shows)
        return None if self.unread is None or self.read is None else self.unread + self.read


UNKNOWN = Notifications()


@dataclass(frozen=True)
class Badges:
    """The fields of github.notifications."""

    top: int | None
    top_color: str
    bottom: int | None
    bottom_color: str


def others(setting: str) -> list[dict]:
    """What a menu offers besides its default."""
    return [
        {"value": value, "label": label}
        for value, label in SHOWS.items()
        if value != DEFAULTS[setting]
    ]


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
    widgets = ("github",)

    def __init__(self) -> None:
        self.settings: dict[str, dict] = {}  # of every widget, by its name
        self.notifications = UNKNOWN
        self.sent: dict[str, Badges] = {}  # the last ones each widget got, by its name
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.fetch: Future[Notifications] | None = None  # the one in progress
        self.next_poll = 0.0
        self.expires = 0.0  # when to stop showing `notifications`, unless a fetch succeeds
        self.last_error = ""

    @property
    def choices(self) -> Choices:
        return {"github": {name: others(name) for name in ("top_shows", "bottom_shows")}}

    def on_settings(self, widgets: list[dict]) -> None:
        self.settings = {widget["name"]: widget.get("settings", {}) for widget in widgets}
        # The next widget may get the name of one that left
        self.sent = {name: sent for name, sent in self.sent.items() if name in self.settings}

    def on_connect(self, board: Link) -> None:
        self.sent = {}
        self.send_changes(board)

    def tick(self, board: Link, now: float) -> None:
        self.poll_github(board, now)
        self.send_changes(board)

    def poll_github(self, board: Link, now: float) -> None:
        if self.fetch is None:
            if board.connected and now >= self.next_poll:
                self.fetch = self.worker.submit(fetch_notifications)
        elif self.fetch.done():
            fetch, self.fetch = self.fetch, None
            self.next_poll = now + POLL_S
            self.notifications = self.result(fetch, now)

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

    def badges(self, settings: dict) -> Badges:
        """The badges of a widget with these settings."""

        def get(setting: str, options: Iterable[str]) -> str:
            value = settings.get(setting)
            return value if value in tuple(options) else DEFAULTS[setting]

        return Badges(
            top=self.notifications.count(get("top_shows", SHOWS)),
            top_color=get("top_color", COLORS),
            bottom=self.notifications.count(get("bottom_shows", SHOWS)),
            bottom_color=get("bottom_color", COLORS),
        )

    def send_changes(self, board: Link) -> None:
        """Send every widget its badges, if they aren't what it got last. New settings can change
        them too."""
        for name, settings in self.settings.items():
            badges = self.badges(settings)
            if badges != self.sent.get(name):
                self.sent[name] = badges
                board.send("github.notifications", widget=name, **asdict(badges))
