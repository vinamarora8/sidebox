"""Pixels for what the board can display: RGB565, little-endian."""

import numpy as np


def rgb565(rgb: np.ndarray) -> bytes:
    """An image for the board, from rows of pixels with 8 bits per channel: what np.asarray() gives
    for a Pillow image in mode "RGB"."""
    return pack_rgb565(rgb >> (3, 2, 3))


def pack_rgb565(levels: np.ndarray) -> bytes:
    """The same, for channels that are already down to 5, 6 and 5 bits."""
    r, g, b = np.moveaxis(levels.astype("<u2"), -1, 0)
    return (r << 11 | g << 5 | b).tobytes()
