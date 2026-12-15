"""Claude plan usage: the percent used of the session, weekly and Fable limits.

Topic: claude.usage.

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

Usage = dict[str, int | None]  # percent used by limit, None if unknown
UNKNOWN: Usage = {"session": None, "weekly": None, "fable": None}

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
    usage = dict(UNKNOWN)
    for limit in report["rate_limits"]["limits"]:
        name = limit_name(limit)
        if name is not None:
            usage[name] = min(max(round(limit["percent"]), 0), 100)
    return usage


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


class Claude(Provider):
    name = "claude"

    def __init__(self) -> None:
        self.usage = UNKNOWN
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.fetch: Future[Usage] | None = None  # the one in progress
        self.next_poll = 0.0
        self.expires = 0.0  # when to stop showing `usage`, unless a fetch succeeds
        self.last_error = ""

    def on_connect(self, board: Link) -> None:
        self.send(board)

    def tick(self, board: Link, now: float) -> None:
        if self.fetch is None:
            if board.connected and now >= self.next_poll:
                self.fetch = self.worker.submit(fetch_usage)
        elif self.fetch.done():
            fetch, self.fetch = self.fetch, None
            self.next_poll = now + POLL_S
            self.update(board, self.result(fetch, now))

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

    def update(self, board: Link, usage: Usage) -> None:
        if usage != self.usage:
            log.info("%s", usage)
            self.usage = usage
            self.send(board)

    def send(self, board: Link) -> None:
        board.send("claude.usage", **self.usage)
