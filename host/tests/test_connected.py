"""The lock that says whether the board is connected.

The app's side of it, and what happens when the helper crashes, is in configurator/tests/mac.swift.
"""

import subprocess
import sys
from pathlib import Path

from sidebox_host.connected import ConnectedLock

# Another process, since a process never gets in the way of its own locks
TRY_TO_LOCK = """
import fcntl, sys
fcntl.lockf(open(sys.argv[1], "r+"), fcntl.LOCK_EX | fcntl.LOCK_NB)
"""


def is_locked(file: Path) -> bool:
    command = [sys.executable, "-c", TRY_TO_LOCK, file]
    return subprocess.run(command, capture_output=True).returncode != 0


def test_locked_only_while_connected(tmp_path: Path):
    file = tmp_path / "sidebox" / "connected.lock"
    lock = ConnectedLock(file)
    assert not is_locked(file)
    for connected in (True, True, False, True):
        lock.update(connected)
        assert is_locked(file) == connected
