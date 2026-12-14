# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "numpy>=1.26",
#     "pillow>=10",
#     "pyobjc-framework-Cocoa>=10",
#     "pyserial>=3.5",
# ]
# ///
"""sidebox Mac helper: sends Spotify's now-playing info and album art to the board over USB.

Usage:
    uv run host/sidebox_host.py [--port /dev/cu.usbmodemXXXX]

Spotify is read and controlled through AppleScript (macOS asks once for permission to control
Spotify). The helper also listens for Spotify's playback notifications, so play/pause and
track changes reach the board right away instead of waiting for the next poll. Touch controls
on the board come back as commands, which the helper runs in Spotify.
"""

import argparse
import io
import json
import struct
import time
import unicodedata
import urllib.request
from collections import OrderedDict

import numpy as np
import serial
from Foundation import (
    NSAppleScript,
    NSDate,
    NSDefaultRunLoopMode,
    NSDistributedNotificationCenter,
    NSObject,
    NSRunLoop,
)
from PIL import Image
from serial.tools import list_ports

# --- Wire protocol: keep in sync with firmware/main/proto.h ---
MAGIC = b"\xa5\x5a"
MSG_STATE = 0x01  # Mac -> board
MSG_ART = 0x02    # Mac -> board
MSG_CMD = 0x10    # board -> Mac: {"cmd": "play_pause" | "next" | "prev"}
ART_SIDE = 360  # px; must match UI_ART_SIDE in ui/ui.h (the board shows art unscaled)

POLL_S = 1.0  # also a heartbeat: the board goes idle after 5s without a message
USB_PRODUCT = "sidebox"


def frame(kind: int, payload: bytes) -> bytes:
    return MAGIC + struct.pack("<BI", kind, len(payload)) + payload


# --- Spotify ---

SEP = "\x1f"  # ASCII unit separator, won't show up in track names
SPOTIFY_SCRIPT = """
if application "Spotify" is not running then return "none"
tell application "Spotify"
    try
        set t to current track
        set out to {player state as string, name of t, artist of t, album of t, (duration of t) as string, (round ((player position) * 1000)) as string, artwork url of t}
    on error
        return "none"
    end try
end tell
set AppleScript's text item delimiters to (character id 31)
return out as string
"""

# Touch controls from the board, sent straight to Spotify (not system-wide media keys)
SPOTIFY_COMMANDS = {
    "play_pause": "playpause",
    "next": "next track",
    # Like Spotify's own button: restart the track, unless we're right at its start
    "prev": """
        if player position > 3 then
            set player position to 0
        else
            previous track
        end if""",
}

INACTIVE = {"active": False}


def ascii_fold(s: str) -> str:
    """The board's fonts only cover ASCII for now: strip accents, replace the rest with '?'."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"',
                                   "–": "-", "—": "-"}))
    return "".join(c if 32 <= ord(c) < 127 else "?" for c in s)


def compile_applescript(source: str) -> NSAppleScript:
    script = NSAppleScript.alloc().initWithSource_(source)
    ok, err = script.compileAndReturnError_(None)
    if not ok:
        raise RuntimeError(f"AppleScript failed to compile: {err}")
    return script


class Spotify:
    def __init__(self) -> None:
        self.script = compile_applescript(SPOTIFY_SCRIPT)
        # `if ... is running` so a command never launches Spotify
        self.commands = {
            name: compile_applescript(
                f'if application "Spotify" is running then\n'
                f'tell application "Spotify"\n{body}\nend tell\nend if'
            )
            for name, body in SPOTIFY_COMMANDS.items()
        }

    def run(self, cmd: str) -> None:
        script = self.commands.get(cmd)
        if script is None:
            print(f"  unknown command from sidebox: {cmd!r}")
            return
        result, err = script.executeAndReturnError_(None)
        if result is None:
            print(f"  {cmd} failed: {err}")

    def read(self) -> tuple[dict, str | None]:
        """Returns (state for the board, artwork URL)."""
        result, err = self.script.executeAndReturnError_(None)
        if result is None:
            code = err.get("NSAppleScriptErrorNumber") if err else None
            if code == -1743:
                raise PermissionError(
                    "Not allowed to control Spotify. Enable it in System Settings > "
                    "Privacy & Security > Automation, then rerun."
                )
            return INACTIVE, None  # e.g. Spotify quit mid-call
        out = result.stringValue()
        if out == "none":
            return INACTIVE, None
        player_state, title, artist, album, duration, position, art_url = out.split(SEP)
        state = {
            "active": player_state != "stopped",
            "playing": player_state == "playing",
            "title": ascii_fold(title),
            "artist": ascii_fold(artist),
            "album": ascii_fold(album),
            "duration_ms": int(duration or 0),
            "position_ms": int(position or 0),
        }
        return state, (art_url or None)


# Spotify posts this distributed notification on play/pause/track change
_spotify_changed = False


class _SpotifyObserver(NSObject):
    def playbackChanged_(self, note):
        global _spotify_changed
        _spotify_changed = True


def watch_spotify() -> NSObject:
    observer = _SpotifyObserver.new()
    NSDistributedNotificationCenter.defaultCenter().addObserver_selector_name_object_(
        observer, "playbackChanged:", "com.spotify.client.PlaybackStateChanged", None
    )
    return observer  # keep a reference, or it gets garbage collected


def pump_run_loop(seconds: float) -> None:
    """Let Cocoa deliver notifications for up to `seconds`."""
    end = time.monotonic() + seconds
    NSRunLoop.currentRunLoop().runMode_beforeDate_(
        NSDefaultRunLoopMode, NSDate.dateWithTimeIntervalSinceNow_(seconds)
    )
    # runMode returns immediately when there's nothing to wait on, so don't busy-loop
    remaining = end - time.monotonic()
    if remaining > 0 and not _spotify_changed:
        time.sleep(remaining)


# --- Album art ---

def encode_art(image_bytes: bytes) -> bytes:
    """Resize to ART_SIDE and pack as RGB565 for the board, with a dark background tint."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    img = img.resize((ART_SIDE, ART_SIDE), Image.LANCZOS)
    px = np.asarray(img, dtype=np.uint16)
    rgb565 = ((px[..., 0] >> 3) << 11) | ((px[..., 1] >> 2) << 5) | (px[..., 2] >> 3)

    # Average color, darkened so white text on top stays readable
    r, g, b = (int(c * 0.35) for c in np.asarray(img.resize((1, 1), Image.BOX)).reshape(3))
    bg = (r << 16) | (g << 8) | b
    return struct.pack("<HHI", ART_SIDE, ART_SIDE, bg) + rgb565.astype("<u2").tobytes()


class ArtCache:
    def __init__(self, size: int = 16) -> None:
        self.size = size
        self.cache: OrderedDict[str, bytes] = OrderedDict()

    def get(self, url: str) -> bytes | None:
        if url in self.cache:
            self.cache.move_to_end(url)
            return self.cache[url]
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                payload = encode_art(resp.read())
        except (OSError, ValueError) as e:  # network errors, bad image data
            print(f"  could not fetch album art: {e}")
            return None
        self.cache[url] = payload
        if len(self.cache) > self.size:
            self.cache.popitem(last=False)
        return payload


# --- USB link ---

class Link:
    def __init__(self, port: str | None) -> None:
        self.port = port
        self.ser: serial.Serial | None = None
        self.sent_art_url: str | None = None
        self.rx = bytearray()

    def find_port(self) -> str | None:
        if self.port:
            return self.port
        for p in list_ports.comports():
            if p.product == USB_PRODUCT:
                return p.device
        return None

    def connect(self) -> bool:
        dev = self.find_port()
        if dev is None:
            return False
        try:
            self.ser = serial.Serial(dev, timeout=0, write_timeout=5)
        except serial.SerialException:
            return False
        self.sent_art_url = None  # the board may have rebooted: resend everything
        self.rx.clear()
        print(f"Connected to sidebox on {dev}")
        return True

    def send(self, kind: int, payload: bytes) -> None:
        assert self.ser is not None
        self.ser.write(frame(kind, payload))

    def receive(self) -> list[tuple[int, bytes]]:
        """Complete frames the board has sent since the last call, as (kind, payload)."""
        assert self.ser is not None
        self.rx += self.ser.read(4096)  # non-blocking (timeout=0)
        frames = []
        while True:
            start = self.rx.find(MAGIC)
            if start < 0:  # no frame start: keep a trailing half of MAGIC, drop the rest
                del self.rx[: len(self.rx) - (self.rx[-1:] == MAGIC[:1])]
                break
            del self.rx[:start]
            if len(self.rx) < 7:
                break
            kind, n = struct.unpack_from("<BI", self.rx, 2)
            if n > 4096:  # not a real header: skip this MAGIC
                del self.rx[:2]
                continue
            if len(self.rx) < 7 + n:
                break
            frames.append((kind, bytes(self.rx[7 : 7 + n])))
            del self.rx[: 7 + n]
        return frames

    def close(self) -> None:
        if self.ser is not None:
            self.ser.close()
        self.ser = None


def describe(state: dict) -> str:
    if not state["active"]:
        return "nothing playing"
    icon = "playing" if state["playing"] else "paused"
    return f"{icon}: {state['title']} - {state['artist']}"


def main() -> None:
    global _spotify_changed
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", help="serial port of the board (default: auto-detect by USB name)")
    args = parser.parse_args()

    spotify = Spotify()
    _observer = watch_spotify()  # must stay alive
    link = Link(args.port)
    art = ArtCache()

    state, art_url = INACTIVE, None
    last_desc = None
    next_poll = next_connect = 0.0
    print("Looking for sidebox... (Ctrl+C to quit)")

    while True:
        pump_run_loop(0.02)
        now = time.monotonic()
        send_now = False

        if link.ser is None and now >= next_connect:
            next_connect = now + 1.0
            send_now |= link.connect()

        # Touch controls from the board: run them, then report Spotify's new state right away
        try:
            frames = link.receive() if link.ser else []
        except (serial.SerialException, OSError) as e:
            print(f"Lost connection to sidebox ({e}), retrying...")
            link.close()
            frames = []
        for kind, payload in frames:
            if kind == MSG_CMD:
                cmd = json.loads(payload).get("cmd", "")
                print(f"  sidebox: {cmd}")
                spotify.run(cmd)
                _spotify_changed = True

        if _spotify_changed or now >= next_poll:
            _spotify_changed = False
            next_poll = now + POLL_S
            state, art_url = spotify.read()
            send_now = True
            desc = describe(state)
            if desc != last_desc:
                print(desc)
                last_desc = desc

        if link.ser is None or not send_now:
            continue
        try:
            link.send(MSG_STATE, json.dumps(state).encode())
            if state["active"] and art_url and art_url != link.sent_art_url:
                payload = art.get(art_url)
                if payload is not None:
                    link.send(MSG_ART, payload)
                    link.sent_art_url = art_url
        except (serial.SerialException, OSError) as e:
            print(f"Lost connection to sidebox ({e}), retrying...")
            link.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except PermissionError as e:
        raise SystemExit(str(e))
