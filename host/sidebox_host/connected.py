"""Tells other programs on the Mac (the app in configurator/mac/) that the board is connected.

The helper holds a lock on CONNECTED for as long as it is. macOS releases it when the helper exits,
no matter how, so it can't be out of date like something written into a file could.
"""

from __future__ import annotations

import fcntl
from pathlib import Path

from sidebox_host.layout_file import LAYOUT

CONNECTED = LAYOUT.with_name("connected.lock")


class ConnectedLock:
    def __init__(self, file: Path = CONNECTED) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        self.file = file.open("a+")  # a shared lock needs a file that's open for reading
        self.held = False

    def update(self, connected: bool) -> None:
        if connected == self.held:
            return
        if connected:
            self.file.truncate(0)  # before locking, so nobody sees the last board's firmware
        # Shared, so that it never has to wait for another helper
        fcntl.lockf(self.file, fcntl.LOCK_SH if connected else fcntl.LOCK_UN)
        self.held = connected

    def firmware(self, digest: str | None) -> None:
        # Empty until the board answers. Older firmware answers without a hash.
        # Closing even a second descriptor for this file would release our lock.
        self.file.truncate(0)
        self.file.write(digest or "-")
        self.file.flush()
