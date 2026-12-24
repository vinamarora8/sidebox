"""For providers that get what they show with a slow call, e.g. from the internet."""

import logging
from collections.abc import Callable
from concurrent.futures import Executor, Future, ThreadPoolExecutor
from typing import Generic, TypeVar

from sidebox_host.link import Link

T = TypeVar("T")

log = logging.getLogger(__name__)


class FetchError(Exception):
    """Couldn't fetch it (logged out, offline, rate limited, ...). What it says goes in the log."""


class Fetched(Generic[T]):
    """What a slow call returned last, in `value`. It runs every `poll_s` on a worker thread.

    While it raises a FetchError, the last value stays for up to `keep_s`. After that it's `unknown`
    again, like before the first one. Anything else that it raises stops the helper, so turn
    whatever can go wrong into a FetchError.
    """

    def __init__(
        self, what: str, fetch: Callable[[], T], unknown: T, *, poll_s: float, keep_s: float
    ) -> None:
        self.what = what  # for the log
        self.fetch = fetch
        self.unknown = self.value = unknown
        self.poll_s = poll_s
        self.keep_s = keep_s
        self.worker: Executor = ThreadPoolExecutor(max_workers=1)
        self.running: Future[T] | None = None  # the call in progress
        self.next_poll = 0.0
        self.expires = 0.0  # when to stop showing `value`, unless a call works
        self.last_error = ""

    def update(self, board: Link, now: float) -> None:
        """Call this in every tick()."""
        if self.running is None:
            if board.connected and now >= self.next_poll:
                self.running = self.worker.submit(self.fetch)
        elif self.running.done():
            call, self.running = self.running, None
            self.next_poll = now + self.poll_s
            self.take(call, now)

    def take(self, call: Future[T], now: float) -> None:
        try:
            self.value = call.result()
        except FetchError as e:
            if str(e) != self.last_error:  # say it once, not every poll_s
                log.warning("could not fetch %s: %s", self.what, e)
            self.last_error = str(e)
            if now >= self.expires:
                self.value = self.unknown
            return
        self.last_error = ""
        self.expires = now + self.keep_s
