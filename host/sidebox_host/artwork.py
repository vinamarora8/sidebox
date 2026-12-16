"""The images the board shows: for an album cover the art and the blurred backdrop, and the icon of
a Slack workspace or the user's own image for it.

All are RGB565, little-endian, at exactly the size the board shows them. After the pixels of an icon
comes how see-through each one is.
"""

import base64
import io
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

ART_SIDE = 252  # px; must match ART_SIDE in ui/widgets/player.c
ICON_SIDE = 68  # px; must match ICON_SIDE in ui/widgets/slack.c

# The small Slack logo on an icon, from `.slack-mark` and `.workspace-icon` in
# design/widgets/slack.css
_MARK = Path(__file__).with_name("slack_mark.png")
_MARK_CENTER = (14, 54)  # px, in the icon
_MARK_GAP = 16  # px from its middle to the icon around it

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

_NEARLY_WHITE = 20  # of 255: how far from white its background can be. JPEGs have some noise
_FAINT = 60  # of 255: something next to the background that's no further from white is noise too
_DARK = 70  # of 255: what's darker than this is hard to see on a button


def read_cover(image_bytes: bytes) -> Image.Image:
    """Decode a cover, at the size of the art: enough for both images, and cheap to keep."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    return img.resize((ART_SIDE, ART_SIDE), Image.LANCZOS)


def art(cover: Image.Image) -> bytes:
    return _pack(np.asarray(cover) >> (3, 2, 3))


def icon(image_bytes: bytes, remove_white: bool) -> bytes:
    """An icon, as it is or without the white around it: RGB565 pixels, then a byte with the alpha
    of each. Its corners stay, since the board rounds them. ValueError if it has another size."""
    img = Image.open(io.BytesIO(image_bytes))
    if img.size != (ICON_SIDE, ICON_SIDE):  # before decoding it
        raise ValueError(f"not {ICON_SIDE}x{ICON_SIDE}")
    img = img.convert("RGBA")
    on_white = Image.alpha_composite(Image.new("RGBA", img.size, "white"), img)
    if not _is_see_through(img):
        img = _without_white(on_white) if remove_white else on_white
    return _with_alpha(img if _is_bright_enough(img) else on_white)


def own_icon(image_bytes: bytes) -> bytes:
    """The user's own image in the place of an icon, as big as fits. See-through around it."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    return _with_alpha(ImageOps.pad(img, (ICON_SIDE, ICON_SIDE), Image.LANCZOS, "#0000"))


@lru_cache
def icon_url(icon: bytes) -> str:
    """An icon from here as a PNG in a data: URL, so that the Mac app can show the same one."""
    file = io.BytesIO()
    _to_image(icon).save(file, "PNG")
    return f"data:image/png;base64,{base64.b64encode(file.getvalue()).decode()}"


def with_slack_mark(icon: bytes) -> bytes:
    """An icon from here with a small Slack logo in its corner, and a round gap around that."""
    img = _to_image(icon)
    x, y = _MARK_CENTER
    rows, columns = np.indices(img.size)
    distance = np.hypot(columns + 0.5 - x, rows + 0.5 - y)
    outside = np.clip(distance - _MARK_GAP + 0.5, 0, 1)  # with a smooth edge
    alpha = np.asarray(img.getchannel("A")) * outside
    img.putalpha(Image.fromarray(alpha.round().astype(np.uint8)))
    mark = Image.open(_MARK).convert("RGBA")
    img.alpha_composite(mark, (x - mark.width // 2, y - mark.height // 2))
    return _with_alpha(img)


def _to_image(icon: bytes) -> Image.Image:
    """The opposite of _with_alpha()."""
    count = ICON_SIDE * ICON_SIDE
    pixels = np.frombuffer(icon, "<u2", count)
    levels = np.stack([pixels >> 11, pixels >> 5 & 63, pixels & 31], axis=-1)
    rgb = (levels * (255 / np.float32((31, 63, 31)))).round().astype(np.uint8)
    alpha = np.frombuffer(icon, np.uint8, offset=2 * count)
    rgba = np.column_stack([rgb, alpha]).reshape(ICON_SIDE, ICON_SIDE, 4)
    return Image.fromarray(rgba, "RGBA")


def _with_alpha(img: Image.Image) -> bytes:
    rgba = np.asarray(img)
    return _pack(rgba[..., :3] >> (3, 2, 3)) + rgba[..., 3].tobytes()


def _is_see_through(img: Image.Image) -> bool:
    return img.getchannel("A").getextrema()[0] < 128


def _is_bright_enough(img: Image.Image) -> bool:
    """Whether most of what's there can be seen on a button, which is dark: a black logo can't."""
    rgba = np.asarray(img)
    shown = rgba[..., 3] / 255
    bright = np.asarray(img.convert("L")) >= _DARK
    return bool((shown * bright).sum() > shown.sum() / 2)


def _without_white(img: Image.Image) -> Image.Image:
    """The image with the white around it see-through, if it has that. White inside stays."""
    ink = 255 - np.asarray(img)[..., :3].astype(np.float32)  # what a pixel has on top of white
    amount = ink.max(axis=-1)
    white = amount <= _NEARLY_WHITE
    border = np.concatenate([white[0], white[-1], white[1:-1, 0], white[1:-1, -1]])
    if border.mean() < 0.5:  # it has another background, with some white in it
        return img
    around = _connected_to_border(white)
    # The pixels along the edge are a mix of white and the color next to them. With the share of
    # that color as their alpha, there's neither a white rim nor a jagged one.
    edge = _neighborhoods(around, 1).any(axis=0) & ~around
    nearby = _neighborhoods(amount, 2).argmax(axis=0)
    color = np.take_along_axis(_neighborhoods(ink, 2), nearby[None, ..., None], axis=0)[0]
    share = (ink * color).sum(axis=-1) / np.maximum((color * color).sum(axis=-1), 1)
    noise = edge & (color.max(axis=-1) < _FAINT)
    alpha = np.select([around | noise, edge], [0, np.clip(share, 0, 1)], 1)
    rgb = 255 - np.where(edge[..., None], color, ink)
    return Image.fromarray(np.dstack([rgb, 255 * alpha]).round().astype(np.uint8), "RGBA")


def _connected_to_border(mask: np.ndarray) -> np.ndarray:
    """The part of the mask that can be reached from outside of the image."""
    # A copy, because floodfill() does nothing to an image that shares its memory with an array
    outside = Image.fromarray(np.pad(mask, 1, constant_values=True).astype(np.uint8)).copy()
    ImageDraw.floodfill(outside, (0, 0), 2)
    return np.asarray(outside)[1:-1, 1:-1] == 2


def _neighborhoods(values: np.ndarray, reach: int) -> np.ndarray:
    """The square around each pixel, `reach` pixels to each side: one copy of `values` for each
    place in it, shifted."""
    h, w = values.shape[:2]
    padded = np.pad(values, [(reach, reach)] * 2 + [(0, 0)] * (values.ndim - 2), mode="edge")
    places = range(2 * reach + 1)
    return np.stack([padded[y : y + h, x : x + w] for y in places for x in places])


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
