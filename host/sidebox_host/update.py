"""Update the board's firmware over its OTG port (`firmware.*` in docs/protocol.md).

Run with `uv run --project host sidebox-otg-update`, after `idf.py -C firmware build`.
"""

import argparse
import contextlib
import errno
import subprocess
import sys
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from sidebox_host.layout import Layout
from sidebox_host.layout_file import message
from sidebox_host.link import Link, LinkError
from sidebox_host.providers.clock import Clock

REPO = Path(__file__).parents[2]
LOGIN_ITEM = REPO / "host/login-item.sh"
IMAGE = REPO / "firmware/build/sidebox.bin"

CHUNK = 64 * 1024  # the flash erases fastest in blocks of this size
REPLY_TIMEOUT_S = 5.0
# New firmware that doesn't work is replaced 60s after it boots (TRIAL_MS in firmware/main/update.c)
RESTART_TIMEOUT_S = 90.0

# ESP-IDF puts a description of the app (esp_app_desc_t) at a fixed place in its image
APP_DESC_MAGIC = (32, b"\x32\x54\xcd\xab")
VERSION, PROJECT = slice(48, 80), slice(80, 112)


class UpdateError(Exception):
    """Why the update didn't happen, for the user."""


def read_image(path: Path) -> bytes:
    try:
        image = path.read_bytes()
    except OSError as e:
        raise UpdateError(
            f"Can't read {path}: {e.strerror}. Run `idf.py -C firmware build`."
        ) from e

    def text(field: slice) -> str:
        return image[field].split(b"\0")[0].decode(errors="replace")

    offset, magic = APP_DESC_MAGIC
    if not image.startswith(magic, offset) or text(PROJECT) != "sidebox":
        raise UpdateError(f"{path} isn't the sidebox firmware.")
    # Not the build time in the description: an incremental build doesn't update it
    built = datetime.fromtimestamp(path.stat().st_mtime)
    print(f"New firmware: {text(VERSION)}, built {built:%Y-%m-%d %H:%M:%S}")
    return image


@contextlib.contextmanager
def helper_stopped() -> Iterator[None]:
    """Stop the background helper meanwhile: only one process may talk to the board."""
    stop = subprocess.run([LOGIN_ITEM, "stop"], capture_output=True, text=True)
    # launchctl's exit code if it wasn't running, and then it isn't ours to start
    was_running = stop.returncode != errno.ESRCH
    if was_running and stop.returncode:
        raise UpdateError(f"Couldn't stop the helper. {stop.stderr.strip()}")
    try:
        yield
    finally:
        if was_running and subprocess.run([LOGIN_ITEM, "start"], capture_output=True).returncode:
            print("Couldn't start the helper again. Run `host/login-item.sh start`.")


class Board:
    """The board during an update. Sends it the layout, and the time every second, like the helper
    does: this keeps the dashboard up, and shows new firmware that it can hear the Mac."""

    def __init__(self, port: str | None) -> None:
        self.link = Link(port)
        self.layout = Layout()
        self.clock = Clock()

    def connect(self) -> bool:
        if self.link.connected:
            return True
        if not self.link.connect():
            return False
        # Without the rotation: if that's a new one, the board would restart, which ends the update,
        # or the trial of the new firmware. The helper sends it later.
        self.layout.reload()
        self.link.send("layout", widgets=message(self.layout.current)["widgets"])
        return True

    def receive(self, seconds: float) -> Iterator[dict]:
        """Messages from the board, for up to this long."""
        end = time.monotonic() + seconds
        while (now := time.monotonic()) < end:
            self.clock.tick(self.link, now)
            yield from self.link.receive()
            time.sleep(0.005)

    def reply(self, action: str) -> dict:
        for msg in self.receive(REPLY_TIMEOUT_S):
            if msg.get("action") == "firmware.error":
                raise UpdateError(f"The board refused the update: {msg.get('message')}")
            if msg.get("action") == action:
                return msg
        raise LinkError("no reply")

    def status(self) -> dict:
        self.link.send("firmware.status")
        return self.reply("firmware.status")

    def send_image(self, image: bytes) -> None:
        try:
            for offset in range(0, len(image), CHUNK):
                chunk = image[offset : offset + CHUNK]
                self.link.send_blob("firmware.chunk", chunk, offset=offset, size=len(image))
                received = self.reply("firmware.progress")["received"]
                print(f"\rSending: {100 * received // len(image)}%", end="", flush=True)
        finally:
            print()

    def wait_for_restart(self, old_slot: str) -> None:
        """Wait until the new firmware has proven itself, or the old one is back."""
        with contextlib.suppress(LinkError):
            for _ in self.receive(REPLY_TIMEOUT_S):
                pass
        self.link.close()
        end = time.monotonic() + RESTART_TIMEOUT_S
        on_trial = False
        while time.monotonic() < end:
            time.sleep(0.2)
            try:
                if not self.connect():
                    continue
                status = self.status()
                if status["slot"] == old_slot:
                    raise UpdateError(
                        "The new firmware doesn't work, so the board went back to "
                        f"{status['version']}."
                    )
                if not status["trial"]:
                    print(f"Done: the board runs {status['version']}.")
                    return
                if not on_trial:
                    print("The new firmware is up. Checking that it stays up (~10s)...")
                    on_trial = True
                for _ in self.receive(1.0):
                    pass
            except LinkError:
                self.link.close()
        raise UpdateError("The board didn't come back. Flash it over UART (see README).")


def update(image: bytes, port: str | None) -> None:
    board = Board(port)
    try:
        try:
            if not board.connect():
                raise UpdateError(
                    "Can't open the board's OTG port. Is it plugged in? Is a helper running in a "
                    "terminal?"
                )
            before = board.status()
        except LinkError as e:
            raise UpdateError(
                "The board didn't answer. If its firmware is from before updates over OTG, flash "
                "it over UART once (see README)."
            ) from e
        if before["trial"]:
            raise UpdateError("The board is still checking its last update. Try again in ~10s.")
        print(f"On the board: {before['version']}")
        try:
            board.send_image(image)
        except LinkError as e:
            raise UpdateError(f"Lost the board ({e}). It keeps its current firmware.") from e
        print("Restarting... (if the new firmware hangs, it takes a minute to go back)")
        board.wait_for_restart(before["slot"])
    finally:
        board.link.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Update sidebox's firmware over its OTG port")
    parser.add_argument("image", nargs="?", type=Path, default=IMAGE, help=f"default: {IMAGE}")
    parser.add_argument("--port", help="the board's serial port (default: find it by USB name)")
    args = parser.parse_args()
    try:
        image = read_image(args.image)
        with helper_stopped():
            update(image, args.port)
    except UpdateError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")
