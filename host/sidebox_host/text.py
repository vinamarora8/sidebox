"""Text helpers for what the board can display."""

import unicodedata

# Curly quotes and dashes -> ASCII
_TYPOGRAPHY = str.maketrans(
    {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"}
)


def board_text(s: str) -> str:
    """The board's fonts only cover ASCII for now: strip accents, replace the rest with '?'."""
    s = unicodedata.normalize("NFKD", s).translate(_TYPOGRAPHY)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return "".join(c if 32 <= ord(c) < 127 else "?" for c in s)
