"""Entry point for Sidebox.app's launch agent. launchd doesn't expand ~ in log paths."""

import os
import sys
from pathlib import Path

log = Path.home() / "Library/Logs/sidebox-host.log"
log.parent.mkdir(parents=True, exist_ok=True)
with log.open("ab") as output:
    os.dup2(output.fileno(), 1)
    os.dup2(output.fileno(), 2)

# The last argument identifies this build to the app. The helper has no use for it.
sys.argv.pop()

from sidebox_host.app import main  # noqa: E402

main()
