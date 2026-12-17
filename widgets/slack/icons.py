"""The icons on the Slack buttons: downloads the ones of the workspaces from Slack's servers, and
turns them and the user's own images into pixels for the board.

The links come from a file that isn't ours (see provider.py), so only ones to the servers
that Slack has its icons on are followed.
"""

import base64
import http.client
import io
import logging
import re
import urllib.request
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

import numpy as np
from PIL import Image, ImageChops, ImageOps
from sidebox_host.pixels import rgb565

LINK = re.compile(r"https://(avatars|a)\.slack-edge\.com/[!-~]+")
TIMEOUT_S = 10.0
MAX_BYTES = 1024 * 1024  # they are a few KB
RETRY_S = 60.0  # the helper starts at login, which can be before the Mac is online

ICON_SIDE = 68  # px; must match ICON_SIDE in widget.c

# The small Slack logo on an icon, from `.slack-mark` and `.workspace-icon` in design.css
MARK = Path(__file__).with_name("slack_mark.png")
MARK_CORNER = (1, 41)  # px, its top left one in the icon
MARK_CENTER = (14, 54)
MARK_GAP = 16  # px from its center to the icon around it

log = logging.getLogger(__name__)


class IconError(Exception):
    """Couldn't get an icon (offline, it's gone, ...)."""


class Icon(NamedTuple):
    pixels: bytes  # for the board
    url: str  # the image as it is in a data: URL, for the Mac app


def icon_pixels(image_bytes: bytes) -> bytes:
    """An icon or image as big as fits, with the small Slack logo on it. Its corners stay, since the
    board rounds them. After the RGB565 pixels comes the alpha of each, in a byte."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    img = ImageOps.pad(img, (ICON_SIDE, ICON_SIDE), Image.LANCZOS, "#0000")
    add_slack_mark(img)
    rgba = np.asarray(img)
    return rgb565(rgba[..., :3]) + rgba[..., 3].tobytes()


def add_slack_mark(img: Image.Image) -> None:
    """Put the small logo on an icon, with a round gap around it."""
    middles = np.indices(img.size)[::-1] + 0.5  # x and y of every pixel
    distance = np.hypot(*(middles - np.reshape(MARK_CENTER, (2, 1, 1))))
    outside = 255 * np.clip(distance - MARK_GAP + 0.5, 0, 1)  # with a smooth edge
    gap = Image.fromarray(outside.astype(np.uint8))
    img.putalpha(ImageChops.multiply(img.getchannel("A"), gap))
    img.alpha_composite(Image.open(MARK).convert("RGBA"), MARK_CORNER)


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
        pixels = icon_pixels(content)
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
