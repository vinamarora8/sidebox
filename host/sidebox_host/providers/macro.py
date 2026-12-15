"""Macros: what the board's macro buttons do on the Mac.

Topic: macro.state. Action: macro.run.

- mic: mutes the microphone.
- focus: do not disturb. macOS has no API for it, only Shortcuts does. So it runs two shortcuts
  that the user makes once (see FOCUS_SHORTCUTS and the README).
- screenshot: opens the Mac's screenshot toolbar, like Cmd-Shift-5. Taking one directly would need
  the Screen Recording permission.
- lock: locks the screen.
"""

import ctypes
import logging
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from sidebox_host import microphone
from sidebox_host.link import Link
from sidebox_host.providers.base import Provider

POLL_S = 0.1  # the microphone can also be muted on the Mac. A read takes well under 1ms
RESEND_S = 1.0  # resend unchanged state this often, like the other topics
TIMEOUT_S = 10.0  # for the commands below; a shortcut takes about a second

FOCUS_SHORTCUTS = {True: "Do Not Disturb On", False: "Do Not Disturb Off"}

# Private, but there's no public way to lock the screen that works whatever the user's settings are
LOGIN_FRAMEWORK = "/System/Library/PrivateFrameworks/login.framework/Versions/Current/login"

log = logging.getLogger(__name__)


def run_command(*args: str) -> str | None:
    """The command's output, or None if it failed."""
    try:
        return subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("%s failed: %s", args[0], e)
        return None


def has_focus_shortcuts() -> bool:
    names = (run_command("shortcuts", "list") or "").splitlines()
    return all(shortcut in names for shortcut in FOCUS_SHORTCUTS.values())


def lock_screen() -> None:
    ctypes.CDLL(LOGIN_FRAMEWORK).SACLockScreenImmediate()


class Macro(Provider):
    name = "macro"

    def __init__(self) -> None:
        self.worker = ThreadPoolExecutor(max_workers=1)  # for commands: they'd block the main loop
        # What the board last asked for. Reading the real state needs Full Disk Access, so a change
        # made on the Mac isn't noticed. None: the shortcuts don't exist
        self.focus: bool | None = None
        self.sent: dict = {}
        self.next_poll = 0.0
        self.next_resend = 0.0

    def on_connect(self, board: Link) -> None:
        if not has_focus_shortcuts():  # ~20ms
            log.info("no do not disturb: it needs the shortcuts %s", [*FOCUS_SHORTCUTS.values()])
            self.focus = None
        elif self.focus is None:
            self.focus = False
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
            case {"action": "macro.run", "id": "focus", "on": bool(on)} if self.focus is not None:
                self.focus = on
                self.worker.submit(self.set_focus, on)
            case {"action": "macro.run", "id": "screenshot"}:
                self.worker.submit(run_command, "open", "-a", "Screenshot")
            case {"action": "macro.run", "id": "lock"}:
                lock_screen()
            case _:
                log.warning("ignoring bad action %s", msg)
        self.refresh(board)  # report the new state right away

    def set_focus(self, on: bool) -> None:
        """Takes about a second, so it runs on the worker thread."""
        if run_command("shortcuts", "run", FOCUS_SHORTCUTS[on]) is None:
            self.focus = not on

    def refresh(self, board: Link) -> None:
        now = time.monotonic()
        self.next_poll = now + POLL_S
        state = {"mic": microphone.is_muted(), "focus": self.focus}
        if state != self.sent or now >= self.next_resend:
            board.send("macro.state", **state)
            self.sent = state
            self.next_resend = now + RESEND_S
