"""Claude plan usage: the percent left of the session, weekly and Fable limits, and the pace.

Topic: claude.usage, which each `claude` widget gets with its own settings applied: they can turn
the numbers around, into the percent used.

The numbers come from Claude Code: `/usage` as a prompt answers with a structured report (see
SDKUsageReport in https://code.claude.com/docs/en/agent-sdk/typescript, marked experimental).
Claude Code uses its own login, so no credentials pass through here. It runs no model, so asking
doesn't count against the limits. Needs Claude Code 2.1.273+, logged in with `/login`.
"""

import json
import logging
import os
import shutil
import subprocess
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sidebox_host.link import Link
from sidebox_host.providers.base import Provider

POLL_S = 5 * 60.0  # the numbers move over minutes, and Claude's usage endpoint is rate limited
KEEP_S = 60 * 60.0  # how long the last numbers stay up while fetching fails

# The login item runs with a minimal PATH, so also look where Claude Code gets installed
CLAUDE_PATH = os.pathsep.join(
    [os.environ.get("PATH", ""), os.path.expanduser("~/.local/bin"), "/opt/homebrew/bin"]
)
CLAUDE_ARGS = ["-p", "/usage", "--output-format", "stream-json", "--verbose"]
# Skip the user's hooks, plugins and MCP servers, and don't leave a session behind every poll
CLAUDE_ARGS += ["--safe-mode", "--strict-mcp-config", "--no-session-persistence"]
TIMEOUT_S = 60.0  # it normally takes ~2s

# The limits on the board, and how long each one's window is
WINDOWS = {"session": timedelta(hours=5), "weekly": timedelta(days=7), "fable": timedelta(days=7)}


@dataclass(frozen=True)
class Usage:
    """By limit. A limit that Claude Code doesn't report is missing."""

    percent_left: dict[str, int]
    resets_at: dict[str, datetime]


UNKNOWN = Usage(percent_left={}, resets_at={})

log = logging.getLogger(__name__)


class FetchError(Exception):
    """Couldn't get the usage (logged out, offline, rate limited, ...)."""


def fetch_usage() -> Usage:
    """Ask Claude Code for the current usage. Takes seconds, so it runs on a worker thread."""
    claude = shutil.which("claude", path=CLAUDE_PATH)
    if claude is None:
        raise FetchError("Claude Code isn't installed")
    try:
        out = subprocess.run(
            [claude, *CLAUDE_ARGS],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
        ).stdout
    except (OSError, subprocess.TimeoutExpired) as e:
        raise FetchError(f"Claude Code didn't run: {e}") from e
    try:
        return parse_usage(out)
    except (AttributeError, KeyError, TypeError, ValueError) as e:
        raise FetchError(f"can't read Claude Code's usage report: {e!r}") from e


def parse_usage(out: str) -> Usage:
    """Pick the limits out of Claude Code's output: one JSON message per line."""
    messages = [json.loads(line) for line in out.splitlines()]
    report = next((m["usage_report"] for m in messages if "usage_report" in m), None)
    if report is None:
        raise FetchError("no usage report; is Claude Code up to date and logged in?")
    if report["rate_limits"] is None or report["rate_limits"]["limits"] is None:
        raise FetchError("Claude Code couldn't get it (offline or rate limited?)")
    usage = Usage(percent_left={}, resets_at={})
    for limit in report["rate_limits"]["limits"]:
        name = limit_name(limit)
        if name is None:
            continue
        usage.percent_left[name] = to_percent(100 - limit["percent"])  # it reports percent used
        if limit["resets_at"] is not None:
            usage.resets_at[name] = datetime.fromisoformat(limit["resets_at"])
    return usage


def to_percent(value: float) -> int:
    return min(max(round(value), 0), 100)


def limit_name(limit: dict) -> str | None:
    """Which field of claude.usage a row of the report goes in. None if the board has no use
    for it."""
    if limit["kind"] == "session":
        return "session"
    if limit["kind"] == "weekly_all":
        return "weekly"
    model = (limit.get("scope") or {}).get("model") or {}
    if limit["kind"] == "weekly_scoped" and model.get("display_name") == "Fable":
        return "fable"
    return None


def pace(limit: str, resets_at: datetime, now: datetime) -> int:
    """Percent of the limit's window left: what would be left if usage were spread evenly."""
    return to_percent(100 * ((resets_at - now) / WINDOWS[limit]))


def usage_message(usage: Usage, now: datetime, settings: dict) -> dict:
    """The fields of claude.usage, for a widget with these settings."""
    paces = {limit: pace(limit, at, now) for limit, at in usage.resets_at.items()}
    show_used = settings.get("show_used") is True

    def shown(percents_left: dict[str, int]) -> dict[str, int | None]:
        percents = {
            limit: 100 - left if show_used else left for limit, left in percents_left.items()
        }
        return {limit: percents.get(limit) for limit in WINDOWS}

    return {**shown(usage.percent_left), "pace": shown(paces)}


class Claude(Provider):
    name = "claude"
    widgets = ("claude",)

    def __init__(self) -> None:
        self.settings: dict[str, dict] = {}  # of every widget, by its name
        self.usage = UNKNOWN
        self.sent: dict[str, dict] = {}  # the last message each widget got, by its name
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.fetch: Future[Usage] | None = None  # the one in progress
        self.next_poll = 0.0
        self.expires = 0.0  # when to stop showing `usage`, unless a fetch succeeds
        self.last_error = ""

    def on_settings(self, widgets: list[dict]) -> None:
        self.settings = {widget["name"]: widget.get("settings", {}) for widget in widgets}
        # The next widget may get the name of one that left
        self.sent = {name: sent for name, sent in self.sent.items() if name in self.settings}

    def on_connect(self, board: Link) -> None:
        self.sent = {}
        self.send_changes(board)

    def tick(self, board: Link, now: float) -> None:
        self.poll_claude(board, now)
        self.send_changes(board)

    def poll_claude(self, board: Link, now: float) -> None:
        if self.fetch is None:
            if board.connected and now >= self.next_poll:
                self.fetch = self.worker.submit(fetch_usage)
        elif self.fetch.done():
            fetch, self.fetch = self.fetch, None
            self.next_poll = now + POLL_S
            self.update(self.result(fetch, now))

    def result(self, fetch: Future[Usage], now: float) -> Usage:
        """The fetched usage, or if that failed, the last one for up to KEEP_S."""
        try:
            usage = fetch.result()
        except FetchError as e:
            if str(e) != self.last_error:  # say it once, not every POLL_S
                log.warning("could not fetch Claude usage: %s", e)
            self.last_error = str(e)
            return self.usage if now < self.expires else UNKNOWN
        self.last_error = ""
        self.expires = now + KEEP_S
        return usage

    def update(self, usage: Usage) -> None:
        if usage.percent_left != self.usage.percent_left:
            log.info("percent left: %s", usage.percent_left)
        self.usage = usage

    def send_changes(self, board: Link) -> None:
        """Send every widget its numbers, if they aren't what it got last. New settings can change
        them too, and the pace moves on its own."""
        now = datetime.now(UTC)
        for name, settings in self.settings.items():
            message = usage_message(self.usage, now, settings)
            if message != self.sent.get(name):
                self.sent[name] = message
                board.send("claude.usage", widget=name, **message)
