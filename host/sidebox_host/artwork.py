"""The images the board shows: for an album cover the art and the blurred backdrop, and the icon of
a Slack workspace.

All are RGB565, little-endian, at exactly the size the board shows them. After the pixels of an icon
comes the alpha of each, in a byte.
"""

import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops

ART_SIDE = 252  # px; must match ART_SIDE in ui/widgets/player.c
ICON_SIDE = 68  # px; must match ICON_SIDE in ui/widgets/slack.c

# The small Slack logo on an icon, from `.slack-mark` and `.workspace-icon` in
# design/widgets/slack.css
_MARK = Path(__file__).with_name("slack_mark.png")
_MARK_CORNER = (1, 41)  # px, its top left one in the icon
_MARK_CENTER = (14, 54)
_MARK_GAP = 16  # px from its center to the icon around it

# The backdrop's look, from `.screen` and `.backdrop` in design/theme.css
BACKDROP_SIDE = 720  # px, the whole screen
_OVERHANG = 96  # how far the cover sticks out of the screen on each side (`inset`)
_BLUR = 90  # like CSS's blur(): the standard deviation
_BRIGHTNESS = 0.4
_SATURATE = 1.2
_SCREEN = (0x07, 0x08, 0x0B)  # shows through where the blur fades out

# The cover is shrunk to this before the blur, which hides the difference completely: the pixels
# are 14px apart on the screen, and the blur is 90px
_BLUR_INPUT_SIDE = 64


def read_cover(image_bytes: bytes) -> Image.Image:
    """Decode a cover, at the size of the art: enough for both images, and cheap to keep."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    return img.resize((ART_SIDE, ART_SIDE), Image.LANCZOS)


def art(cover: Image.Image) -> bytes:
    return _pack(np.asarray(cover) >> (3, 2, 3))


def icon(image_bytes: bytes) -> bytes:
    """An icon with the small Slack logo on it. Its corners stay, since the board rounds them.
    ValueError if it has another size."""
    img = Image.open(io.BytesIO(image_bytes))
    if img.size != (ICON_SIDE, ICON_SIDE):  # before decoding it
        raise ValueError(f"not {ICON_SIDE}x{ICON_SIDE}")
    img = img.convert("RGBA")
    _add_slack_mark(img)
    rgba = np.asarray(img)
    return _pack(rgba[..., :3] >> (3, 2, 3)) + rgba[..., 3].tobytes()


def _add_slack_mark(img: Image.Image) -> None:
    """Put the small logo on an icon, with a round gap around it."""
    middles = np.indices(img.size)[::-1] + 0.5  # x and y of every pixel
    distance = np.hypot(*(middles - np.reshape(_MARK_CENTER, (2, 1, 1))))
    outside = 255 * np.clip(distance - _MARK_GAP + 0.5, 0, 1)  # with a smooth edge
    gap = Image.fromarray(outside.astype(np.uint8))
    img.putalpha(ImageChops.multiply(img.getchannel("A"), gap))
    img.alpha_composite(Image.open(_MARK).convert("RGBA"), _MARK_CORNER)


def backdrop(cover: Image.Image) -> bytes:
    """The cover behind everything, as the design's CSS draws it: blurred, then darkened."""
    small = np.asarray(cover.resize((_BLUR_INPUT_SIDE,) * 2, Image.BOX), dtype=np.float32)
    rgb = np.stack([_BLUR_WEIGHTS @ small[..., i] @ _BLUR_WEIGHTS.T for i in range(3)], axis=-1)
    rgb = np.clip(rgb @ _COLOR_FILTER.T, 0, 255)
    rgb += _SCREEN_SHARE
    # Rounding a gradient this smooth to 5 or 6 bits leaves wide, visible bands. Rounding up or
    # down depending on the pixel breaks them up into noise too fine to see.
    levels = rgb * (np.float32((31, 63, 31)) / 255) + _DITHER
    return _pack(levels.astype(np.uint16))


def _pack(levels: np.ndarray) -> bytes:
    """Pixels with 5, 6 and 5 bit channels as RGB565."""
    r, g, b = np.moveaxis(levels.astype("<u2"), -1, 0)
    return (r << 11 | g << 5 | b).tobytes()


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
