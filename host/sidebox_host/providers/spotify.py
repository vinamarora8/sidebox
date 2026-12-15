"""Spotify: now playing + playback controls, through the desktop app's AppleScript interface.

Topics: spotify.state, spotify.art. Actions: spotify.play_pause / next / prev.

State is polled once a second, and immediately whenever Spotify posts its
"PlaybackStateChanged" notification, so play/pause and track changes show up right away.
Every property read is a ~17ms round trip to Spotify, and polls block the helper's loop (and
so the board's actions), so a poll reads only what changes during a track. The rest is reread
when the track changes.
macOS asks once for permission to control Spotify (Privacy & Security > Automation).
"""

import io
import logging
import time
import urllib.request
from collections import OrderedDict

import numpy as np
from Foundation import NSAppleScript, NSDistributedNotificationCenter, NSObject
from PIL import Image

from sidebox_host.link import Link
from sidebox_host.providers.base import Provider
from sidebox_host.text import board_text

POLL_S = 1.0
NOT_AUTHORIZED = -1743  # AppleScript error: the user hasn't allowed controlling Spotify

log = logging.getLogger(__name__)
ART_SIDE = 360  # px; must match ART_SIDE in ui/views/now_playing.c (shown unscaled)

SEP = "\x1f"  # ASCII unit separator, won't show up in track names

# Read scripts: AppleScript lists of values to read inside `tell application "Spotify"`.
# `as integer` rounds like `round`, which would cost another round trip: inside a tell block,
# `round` is sent to Spotify while coercions run locally.
POLL_VALUES = """{player state as string, ((player position) * 1000) as integer as string, ¬
    id of current track}"""  # ~50ms
TRACK_VALUES = """{id of current track, name of current track, artist of current track, ¬
    album of current track, (duration of current track) as string, ¬
    artwork url of current track}"""  # ~100ms

# Actions, run inside `tell application "Spotify"`
COMMANDS = {
    "spotify.play_pause": "playpause",
    "spotify.next": "next track",
    # Like Spotify's own button: restart the track, unless we're right at its start
    "spotify.prev": """
        if player position > 3 then
            set player position to 0
        else
            previous track
        end if""",
}


def _compile(source: str) -> NSAppleScript:
    script = NSAppleScript.alloc().initWithSource_(source)
    ok, err = script.compileAndReturnError_(None)
    if not ok:
        raise RuntimeError(f"AppleScript failed to compile: {err}")
    return script


def _compile_read(values: str) -> NSAppleScript:
    """A script returning `values` joined by SEP, or "none" when nothing is loaded."""
    return _compile(f"""
if application "Spotify" is not running then return "none"
tell application "Spotify"
    try
        set out to {values}
    on error
        return "none"
    end try
end tell
set AppleScript's text item delimiters to (character id 31)
return out as string
""")


# Set by Spotify's distributed notification. A module global, because the observer is an
# Objective-C object.
_changed = False


class _Observer(NSObject):
    def playbackChanged_(self, note):
        global _changed
        _changed = True


def _encode_art(image_bytes: bytes) -> tuple[bytes, int]:
    """Resize to ART_SIDE and pack as RGB565. Also returns a dark background tint (0xRRGGBB)."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    img = img.resize((ART_SIDE, ART_SIDE), Image.LANCZOS)
    px = np.asarray(img, dtype=np.uint16)
    rgb565 = ((px[..., 0] >> 3) << 11) | ((px[..., 1] >> 2) << 5) | (px[..., 2] >> 3)

    # Average color, darkened so white text on top stays readable
    r, g, b = (int(c * 0.35) for c in np.asarray(img.resize((1, 1), Image.BOX)).reshape(3))
    return rgb565.astype("<u2").tobytes(), (r << 16) | (g << 8) | b


class Spotify(Provider):
    name = "spotify"

    def __init__(self) -> None:
        self.poll_script = _compile_read(POLL_VALUES)
        self.track_script = _compile_read(TRACK_VALUES)
        # `if ... is running` so a command never launches Spotify
        self.commands = {
            action: _compile(
                f'if application "Spotify" is running then\n'
                f'tell application "Spotify"\n{body}\nend tell\nend if'
            )
            for action, body in COMMANDS.items()
        }
        self.observer = _Observer.new()  # must stay referenced to keep receiving
        NSDistributedNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            self.observer, "playbackChanged:", "com.spotify.client.PlaybackStateChanged", None
        )
        self.art_cache: OrderedDict[str, tuple[bytes, int]] = OrderedDict()
        self.sent_art_url: str | None = None
        self.track_id: str | None = None
        self.track: dict = {}  # the current track's fields in spotify.state
        self.art_url: str | None = None
        self.next_poll = 0.0
        self.last_desc = ""
        self.warned_denied = False

    def on_connect(self, board: Link) -> None:
        self.sent_art_url = None
        self.refresh(board)

    def tick(self, board: Link, now: float) -> None:
        if _changed or now >= self.next_poll:
            self.refresh(board)

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        script = self.commands.get(action)
        if script is None:
            log.warning("unknown action %s", action)
            return
        log.info("%s", action)
        result, err = script.executeAndReturnError_(None)
        if result is None:
            log.warning("%s failed: %s", action, err)
        self.refresh(board)  # report the new state right away

    def refresh(self, board: Link) -> None:
        global _changed
        _changed = False
        self.next_poll = time.monotonic() + POLL_S

        state, art_url = self.read()
        desc = (
            f"{'playing' if state['playing'] else 'paused'}: {state['title']} - {state['artist']}"
            if state["active"]
            else "nothing playing"
        )
        if desc != self.last_desc:
            log.info("%s", desc)
            self.last_desc = desc

        board.send("spotify.state", **state)
        if board.connected and state["active"] and art_url and art_url != self.sent_art_url:
            art = self.fetch_art(art_url)
            if art is not None:
                pixels, tint = art
                board.send_blob(
                    "spotify.art", pixels, w=ART_SIDE, h=ART_SIDE, format="rgb565", tint=tint
                )
                self.sent_art_url = art_url

    def read(self) -> tuple[dict, str | None]:
        """Spotify's current state (as sent to the board) and artwork URL."""
        polled = self.run(self.poll_script)
        if polled is None:
            return {"active": False}, None
        player_state, position, track_id = polled
        # Also reread while there's no art URL: Spotify may not have filled it in yet
        if track_id != self.track_id or self.art_url is None:
            if not self.read_track():
                return {"active": False}, None
            if track_id != self.track_id:
                # The track changed between the two reads: poll again, so the state and position
                # belong to the track just read
                polled = self.run(self.poll_script)
                if polled is None:
                    return {"active": False}, None
                player_state, position, _ = polled
        state = {
            "active": player_state != "stopped",
            "playing": player_state == "playing",
            **self.track,
            "position_ms": int(position or 0),
        }
        return state, self.art_url

    def read_track(self) -> bool:
        """Reread the current track's info. False if Spotify has nothing loaded."""
        fields = self.run(self.track_script)
        if fields is None:
            return False
        # Keyed by the id read here, not the polled one, in case the track just changed
        self.track_id, title, artist, album, duration, art_url = fields
        self.track = {
            "title": board_text(title),
            "artist": board_text(artist),
            "album": board_text(album),
            "duration_ms": int(duration or 0),
        }
        self.art_url = art_url or None
        return True

    def run(self, script: NSAppleScript) -> list[str] | None:
        """Run a read script. None if Spotify isn't running or has nothing loaded."""
        result, err = script.executeAndReturnError_(None)
        if result is None:
            # Keep running when denied: the other providers still work, and access may be
            # granted later without a restart
            denied = err and err.get("NSAppleScriptErrorNumber") == NOT_AUTHORIZED
            if denied and not self.warned_denied:
                log.warning(
                    "not allowed to control Spotify; allow it in System Settings > "
                    "Privacy & Security > Automation"
                )
                self.warned_denied = True
            return None  # also when Spotify quit mid-call
        out = result.stringValue()
        return None if out == "none" else out.split(SEP)

    def fetch_art(self, url: str) -> tuple[bytes, int] | None:
        if url in self.art_cache:
            self.art_cache.move_to_end(url)
            return self.art_cache[url]
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                art = _encode_art(resp.read())
        except (OSError, ValueError) as e:  # network errors, bad image data
            log.warning("could not fetch album art: %s", e)
            return None
        self.art_cache[url] = art
        if len(self.art_cache) > 16:
            self.art_cache.popitem(last=False)
        return art
