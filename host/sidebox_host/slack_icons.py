"""The icons of Slack workspaces, from Slack's servers.

The links come from a file that isn't ours (see providers/slack.py), so only ones to the servers
that Slack has its icons on are followed.
"""

import base64
import http.client
import logging
import re
import urllib.request
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import NamedTuple

from sidebox_host import artwork

LINK = re.compile(r"https://(avatars|a)\.slack-edge\.com/[!-~]+")
TIMEOUT_S = 10.0
MAX_BYTES = 1024 * 1024  # they are a few KB
RETRY_S = 60.0  # the helper starts at login, which can be before the Mac is online

log = logging.getLogger(__name__)


class IconError(Exception):
    """Couldn't get an icon (offline, it's gone, ...)."""


class Icon(NamedTuple):
    pixels: bytes  # for the board
    url: str  # the image as it is in a data: URL, for the Mac app


class NoRedirects(urllib.request.HTTPRedirectHandler):
    """Or a link could still lead to any server. A redirect is an HTTPError with this."""

    def redirect_request(self, *args) -> None:
        return None


def download(link: str) -> bytes:
    """What's at this link. Takes a while, so it runs on a worker thread."""
    opener = urllib.request.build_opener(NoRedirects)
    with opener.open(link, timeout=TIMEOUT_S) as response:
        return response.read(MAX_BYTES)


def fetch_icon(link: str) -> Icon:
    if not LINK.fullmatch(link):
        raise IconError("its link isn't one to Slack's icons")
    try:
        content = download(link)
    except (OSError, http.client.HTTPException) as e:
        raise IconError(f"can't download it ({e})") from e
    try:
        pixels = artwork.icon(content)
    except Exception as e:
        raise IconError("it isn't an image") from e
    # Browsers don't care which kind of image it says
    return Icon(pixels, f"data:image/png;base64,{base64.b64encode(content).decode()}")


class SlackIcons:
    """Downloads each icon once, in the background, and keeps it for as long as the helper runs."""

    def __init__(self) -> None:
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.fetches: dict[str, Future[Icon]] = {}  # in progress, by link
        self.icons: dict[str, Icon] = {}  # by link
        self.retry_at: dict[str, float] = {}  # for the links that failed
        self.errors: set[str] = set()  # the ones that are in the log

    def get(self, link: str | None) -> Icon | None:
        """The icon at this link, or None: we don't have it (yet)."""
        return self.icons.get(link)

    def update(self, links: Iterable[str], now: float) -> None:
        """Take the icons that arrived, and start getting the ones of `links` that are missing."""
        for link, fetch in list(self.fetches.items()):
            if fetch.done():
                del self.fetches[link]
                self.take(link, fetch, now)
        for link in links:
            known = link in self.icons or link in self.fetches
            if not known and now >= self.retry_at.get(link, now):
                self.fetches[link] = self.worker.submit(fetch_icon, link)

    def take(self, link: str, fetch: Future[Icon], now: float) -> None:
        try:
            self.icons[link] = fetch.result()
        except IconError as e:
            self.retry_at[link] = now + RETRY_S
            if str(e) not in self.errors:  # say it once, not for every link and every RETRY_S
                log.warning("no icon on a Slack button: %s", e)
                self.errors.add(str(e))
