"""The Mac's output volume: the board's volume rail, mute button and volume button.

Topic: volume.state. Actions: volume.set, volume.mute.

The volume also changes on the Mac (volume keys, menu bar, other apps), so it's polled every
POLL_S. A read takes ~0.3ms, so polling often is cheap, and the board catches key presses within
a tenth of a second. `set volume` is part of AppleScript's Standard Additions, which run inside
the helper: unlike Spotify, no Automation permission is needed.
"""

import functools
import logging
import time

from Foundation import NSAppleScript
from sidebox_host.applescript import compile_script
from sidebox_host.link import Link
from sidebox_host.providers.base import Provider

POLL_S = 0.1
RESEND_S = 1.0  # resend unchanged state this often, like the other topics

log = logging.getLogger(__name__)

READ_SCRIPT = """
set s to get volume settings
return (output volume of s as string) & "," & (output muted of s as string)
"""


@functools.cache  # compiling takes ~15ms: too slow to repeat for every update of a drag
def _set_level_script(level: int) -> NSAppleScript:
    # Like the menu bar slider: changing the volume unmutes
    return compile_script(f"set volume output volume {level} without output muted")


def parse_settings(out: str) -> dict:
    """READ_SCRIPT's output, e.g. "44,false", as a volume.state message (minus the topic)."""
    level, muted = out.split(",")
    if level == "missing value":  # the output device has no volume control (e.g. some HDMI)
        return {"available": False}
    return {"available": True, "level": int(level), "muted": muted == "true"}


class Volume(Provider):
    name = "volume"
    widgets = ("rail", "mute", "volume")

    def __init__(self) -> None:
        self.read_script = compile_script(READ_SCRIPT)
        self.mute_scripts = {
            True: compile_script("set volume with output muted"),
            False: compile_script("set volume without output muted"),
        }
        self.sent: dict = {}
        self.next_poll = 0.0
        self.next_resend = 0.0
        self.warned = False

    def on_connect(self, board: Link) -> None:
        self.sent = {}
        self.refresh(board)

    def tick(self, board: Link, now: float) -> None:
        if now >= self.next_poll:
            self.refresh(board)

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        script = self.action_script(action, msg)
        if script is None:
            log.warning("ignoring bad action %s", msg)
            return
        # volume.set arrives ~10 times a second during a drag: too much for the log
        log.log(logging.INFO if action == "volume.mute" else logging.DEBUG, "%s", msg)
        result, err = script.executeAndReturnError_(None)
        if result is None:
            log.warning("%s failed: %s", action, err)
        self.refresh(board)  # report the new state right away

    def action_script(self, action: str, msg: dict) -> NSAppleScript | None:
        """The script that carries out `action`, or None if it's unknown or malformed."""
        if action == "volume.set":
            level = msg.get("level")
            # bool is an int subclass, so check the exact type
            if type(level) is int and 0 <= level <= 100:
                return _set_level_script(level)
        elif action == "volume.mute":
            muted = msg.get("muted")
            if type(muted) is bool:
                return self.mute_scripts[muted]
        return None

    def refresh(self, board: Link) -> None:
        now = time.monotonic()
        self.next_poll = now + POLL_S
        state = self.read()
        if state != self.sent or now >= self.next_resend:
            board.send("volume.state", **state)
            self.sent = state
            self.next_resend = now + RESEND_S

    def read(self) -> dict:
        result, err = self.read_script.executeAndReturnError_(None)
        if result is None:
            if not self.warned:
                log.warning("can't read the output volume: %s", err)
                self.warned = True
            return {"available": False}
        return parse_settings(result.stringValue())
