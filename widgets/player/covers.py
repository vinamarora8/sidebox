"""Album covers, downloaded from Spotify's servers.

With a bad connection that takes seconds, so it runs on a worker thread: the helper's loop has to go
on, or nothing else on the board works meanwhile.
"""

import io
import logging
import urllib.request
from collections import OrderedDict
from concurrent.futures import Executor, Future, ThreadPoolExecutor
from http.client import HTTPException

from PIL import Image

ART_SIDE = 252  # px; must match ART_SIDE in widget.c
TIMEOUT_S = 5.0
RETRY_S = 1.0
KEEP = 16  # covers

log = logging.getLogger(__name__)


def read_cover(image_bytes: bytes) -> Image.Image:
    """Decode a cover, at the size of the art: enough for the backdrop too, and cheap to keep."""
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as e:  # there's no list of what a broken image can raise
        raise ValueError("it isn't an image") from e
    return img.resize((ART_SIDE, ART_SIDE), Image.LANCZOS)


def download(url: str) -> Image.Image:
    """On the worker thread."""
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as response:
        return read_cover(response.read())


class Covers:
    """Downloads one cover at a time, and keeps the last ones."""

    def __init__(self) -> None:
        self.worker: Executor = ThreadPoolExecutor(max_workers=1)
        # By URL, the last used one last. The same object for the same URL, which tells the backdrop
        # that it's the same art
        self.covers: OrderedDict[str, Image.Image] = OrderedDict()
        self.url = ""  # of the last download
        self.fetch: Future[Image.Image] | None = None  # the download, while it's in progress
        self.failed = ""  # the URL that was asked for last, if its download failed
        self.retry_at = 0.0
        self.last_error = ""

    def get(self, url: str, now: float) -> Image.Image | None:
        """The cover at this URL, or None: it isn't here (yet). Keep asking: that's what starts the
        download, and tries again after it failed."""
        if self.fetch is not None and self.fetch.done():
            self.take(self.fetch, now)
        if url != self.failed:
            self.failed = ""
        if url in self.covers:
            self.covers.move_to_end(url)
            return self.covers[url]
        if self.fetch is None and (not self.failed or now >= self.retry_at):
            self.url = url
            self.fetch = self.worker.submit(download, url)
        return None

    def take(self, fetch: Future[Image.Image], now: float) -> None:
        self.fetch = None
        try:
            self.covers[self.url] = fetch.result()
        except (OSError, HTTPException, ValueError) as e:  # network errors, bad image data
            if str(e) != self.last_error:  # say it once, not every RETRY_S
                log.warning("could not fetch album art: %s", e)
            self.failed, self.retry_at, self.last_error = self.url, now + RETRY_S, str(e)
            return
        self.failed = self.last_error = ""
        if len(self.covers) > KEEP:
            self.covers.popitem(last=False)
