"""The user's own images, which a widget's settings have the name of.

They are in a folder next to the layout file (IMAGES). The Mac app puts them there
(configurator/mac/Images.swift): small PNGs that are named after their contents, and never change.
One that was put there by hand can have any name, and can be replaced.
"""

import logging
from collections.abc import Callable
from pathlib import Path

from sidebox_host.layout_file import LAYOUT

IMAGES = LAYOUT.with_name("images")
MAX_BYTES = 8 * 1024 * 1024  # the app's are ~100KB at most

log = logging.getLogger(__name__)


class ImageError(Exception):
    """Can't show an image. Says why."""


class Images:
    """The images as pixels for the board, which `convert` makes from a file's contents."""

    def __init__(self, convert: Callable[[bytes], bytes], folder: Path = IMAGES) -> None:
        self.convert = convert
        self.folder = folder
        # By name: the version of the file and its pixels, or None if it can't be shown
        self.seen: dict[str, tuple[tuple[int, int] | None, bytes | None]] = {}

    def get(self, name: object) -> bytes | None:
        """The image with the name in a widget's settings, or None if it has none or it can't be
        shown. Call it all the time: it only reads a file that's new."""
        if name is None:
            return None
        name = str(name)  # it can be anything, if the layout was edited by hand
        version = self.version(name)
        if name in self.seen and self.seen[name][0] == version:
            return self.seen[name][1]
        try:
            pixels = self.read(name)
        except ImageError as e:
            log.warning("can't show the image %r: %s", name, e)
            pixels = None
        self.seen[name] = (version, pixels)
        return pixels

    def version(self, name: str) -> tuple[int, int] | None:
        """Different for every other file with this name. None if there's none."""
        try:
            info = (self.folder / name).stat()
        except (OSError, ValueError):
            return None
        return info.st_ino, info.st_mtime_ns

    def read(self, name: str) -> bytes:
        if "/" in name:
            raise ImageError("it has to be in the folder with the images")
        try:
            with (self.folder / name).open("rb") as file:
                content = file.read(MAX_BYTES + 1)
        except (OSError, ValueError) as e:
            raise ImageError(str(e)) from e
        if len(content) > MAX_BYTES:
            raise ImageError(f"it's too big (over {MAX_BYTES} bytes)")
        try:
            return self.convert(content)
        except Exception as e:
            raise ImageError(f"not an image ({type(e).__name__}: {e})") from e
