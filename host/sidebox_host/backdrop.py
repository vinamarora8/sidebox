"""The backdrop: what's behind the widgets on the board. See "Backdrop" in docs/protocol.md.

The helper decides what it is, and the board only shows what it gets: the art of a provider that
offers some while one of its widgets is on the screen, blurred and darkened, or else a color.
"""

import numpy as np
from PIL import Image

from sidebox_host.layout import Layout
from sidebox_host.link import Link
from sidebox_host.pixels import pack_rgb565
from sidebox_host.providers.base import Provider

COLOR = "#07080b"  # without art. The color of `.screen` in design/theme.css

# The look of the art, from `.screen` and `.backdrop` in design/theme.css
BACKDROP_SIDE = 720  # px, the whole screen
_OVERHANG = 96  # how far the cover sticks out of the screen on each side (`inset`)
_BLUR = 90  # like CSS's blur(): the standard deviation
_BRIGHTNESS = 0.4
_SATURATE = 1.2
_SCREEN = tuple(bytes.fromhex(COLOR[1:]))  # shows through where the blur fades out

# The cover is shrunk to this before the blur, which hides the difference completely: the pixels
# are 14px apart on the screen, and the blur is 90px
_BLUR_INPUT_SIDE = 64


class Backdrop:
    """Tells the board what to show behind the widgets, whenever that changes."""

    def __init__(self) -> None:
        self.shown: Image.Image | str | None = None  # the art or the color, None: not known

    def on_connect(self) -> None:
        """The board may have restarted, or have something else from an update."""
        self.shown = None

    def update(self, board: Link, layout: Layout, providers: list[Provider]) -> None:
        """Call this all the time, after the providers' turn. Cheap while nothing changed."""
        if not board.connected:
            return
        background = layout.current.get("background", {})
        art = artwork(layout, providers) if background.get("artwork", True) else None
        if art is None:
            color = background.get("color", COLOR)
            if color != self.shown:
                board.send("backdrop.color", color=color)
                self.shown = color
        elif art is not self.shown:  # providers keep the same object until the cover changes
            pixels = blurred(art)  # ~11ms
            board.send_blob(
                "backdrop.image", pixels, w=BACKDROP_SIDE, h=BACKDROP_SIDE, format="rgb565"
            )
            self.shown = art


def artwork(layout: Layout, providers: list[Provider]) -> Image.Image | None:
    """The art of the first provider that offers some while one of its widgets is on the screen."""
    for provider in providers:
        if layout.widgets(provider.widgets) and provider.artwork is not None:
            return provider.artwork
    return None


def blurred(cover: Image.Image) -> bytes:
    """The pixels for the whole screen, as the design's CSS draws them: blurred, then darkened."""
    small = np.asarray(cover.resize((_BLUR_INPUT_SIDE,) * 2, Image.BOX), dtype=np.float32)
    rgb = np.stack([_BLUR_WEIGHTS @ small[..., i] @ _BLUR_WEIGHTS.T for i in range(3)], axis=-1)
    rgb = np.clip(rgb @ _COLOR_FILTER.T, 0, 255)
    rgb += _SCREEN_SHARE
    # Rounding a gradient this smooth to 5 or 6 bits leaves wide, visible bands. Rounding up or
    # down depending on the pixel breaks them up into noise too fine to see.
    levels = rgb * (np.float32((31, 63, 31)) / 255) + _DITHER
    return pack_rgb565(levels.astype(np.uint16))


def _blur_weights() -> np.ndarray:
    """How much each pixel of the shrunk cover (columns) adds to each one on screen (rows).

    The same for rows and columns of the image. A screen pixel's weights add up to less than 1
    near the edges, where the blur also reaches past the cover.
    """
    step = (BACKDROP_SIDE + 2 * _OVERHANG) / _BLUR_INPUT_SIDE
    cover = (np.arange(_BLUR_INPUT_SIDE) + 0.5) * step - _OVERHANG
    screen = np.arange(BACKDROP_SIDE) + 0.5
    distance = (screen[:, None] - cover) / _BLUR
    return np.float32(np.exp(-(distance**2) / 2) * step / (_BLUR * np.sqrt(2 * np.pi)))


def _color_filter() -> np.ndarray:
    """`brightness() saturate()` as one matrix. CSS defines saturate() with these weights."""
    gray = np.array([0.213, 0.715, 0.072])
    return np.float32(_BRIGHTNESS * (_SATURATE * np.eye(3) + (1 - _SATURATE) * gray))


def _dither() -> np.ndarray:
    """A threshold in 0..1 per pixel, with neighbours as different as possible.

    "Interleaved gradient noise" (Jimenez, 2014): finer than random noise, and without the
    visible grid of an ordered (Bayer) pattern.
    """
    y, x = np.indices((BACKDROP_SIDE, BACKDROP_SIDE))
    return np.float32(52.9829189 * ((0.06711056 * x + 0.00583715 * y) % 1) % 1)[..., None]


_BLUR_WEIGHTS = _blur_weights()
_COLOR_FILTER = _color_filter()
_DITHER = _dither()
_coverage = np.outer(_BLUR_WEIGHTS.sum(axis=1), _BLUR_WEIGHTS.sum(axis=1))[..., None]
_SCREEN_SHARE = (1 - _coverage) * np.float32(_SCREEN)
