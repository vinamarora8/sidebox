"""Macros: what the board's macro buttons do on the Mac.

Topic: macro.state. Action: macro.run.

- mic: mutes the microphone.
- awake: keeps the Mac from sleeping and turning off its screen, with macOS's own `caffeinate`.
- screenshot: opens the Mac's screenshot toolbar, like Cmd-Shift-5. Taking one directly would need
  the Screen Recording permission.
- lock: locks the screen.
"""

import ctypes
import logging
import os
import subprocess
import time

from sidebox_host.link import Link
from sidebox_host.providers.base import Provider

from widgets.macro import microphone

POLL_S = 0.1  # the microphone can also be muted on the Mac. A read takes well under 1ms
RESEND_S = 1.0  # resend unchanged state this often, like the other topics

# No sleep when idle (-i), also not for the screen (-d). It quits along with the helper (-w), so a
# crash doesn't leave the Mac awake for good.
CAFFEINATE = ["/usr/bin/caffeinate", "-d", "-i", "-w", str(os.getpid())]

# Private, but there's no public way to lock the screen that works whatever the user's settings are
LOGIN_FRAMEWORK = "/System/Library/PrivateFrameworks/login.framework/Versions/Current/login"

log = logging.getLogger(__name__)


def open_screenshot_toolbar() -> None:
    subprocess.Popen(["/usr/bin/open", "-a", "Screenshot"])  # without waiting for it to be open


def lock_screen() -> None:
    ctypes.CDLL(LOGIN_FRAMEWORK).SACLockScreenImmediate()


class Macro(Provider):
    name = "macro"
    widgets = ("macro",)

    def __init__(self) -> None:
        self.caffeinate: subprocess.Popen | None = None  # runs while the Mac is kept awake
        self.sent: dict = {}
        self.next_poll = 0.0
        self.next_resend = 0.0

    def on_connect(self, board: Link) -> None:
        self.sent = {}
        self.refresh(board)

    def tick(self, board: Link, now: float) -> None:
        if now >= self.next_poll:
            self.refresh(board)

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        log.info("%s", msg)
        match msg:
            case {"action": "macro.run", "id": "mic", "on": bool(on)}:
                if not microphone.set_muted(on):
                    log.warning("can't mute or unmute the microphone")
            case {"action": "macro.run", "id": "awake", "on": bool(on)}:
                self.keep_awake(on)
            case {"action": "macro.run", "id": "screenshot"}:
                open_screenshot_toolbar()
            case {"action": "macro.run", "id": "lock"}:
                lock_screen()
            case _:
                log.warning("ignoring bad action %s", msg)
        self.refresh(board)  # report the new state right away

    def is_awake(self) -> bool:
        return self.caffeinate is not None and self.caffeinate.poll() is None

    def keep_awake(self, on: bool) -> None:
        if on and not self.is_awake():
            self.caffeinate = subprocess.Popen(CAFFEINATE)
        elif not on and self.caffeinate is not None:
            self.caffeinate.terminate()
            self.caffeinate.wait()  # it quits within milliseconds
            self.caffeinate = None

    def refresh(self, board: Link) -> None:
        now = time.monotonic()
        self.next_poll = now + POLL_S
        state = {"mic": microphone.is_muted(), "awake": self.is_awake()}
        if state != self.sent or now >= self.next_resend:
            board.send("macro.state", **state)
            self.sent = state
            self.next_resend = now + RESEND_S
