"""Install the firmware over the board's UART port. That's for a new board, and for one that can't
be updated over OTG (update.py).

Run with `uv run --project host sidebox-uart-flash`, after `idf.py -C firmware build`.

esptool does the work, in a process of its own. It checks the chip before it writes anything, and
every file afterwards. This only tells it what to write, and reads what it says.
"""

import argparse
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from serial.tools import list_ports

from sidebox_host.update import IMAGE, Output, UpdateError, read_image

BUILD = IMAGE.parent
# In the build folder: what goes where, and the settings of the flash
PLAN = "flasher_args.json"

# The board's USB chip (CH343P). It's a common one, so this can also be another device
USB_IDS = (0x1A86, 0x55D3)
BAUD = 460800

ESPTOOL = [sys.executable, "-I", "-B", "-u", "-m", "esptool"]
WRITING = re.compile(r"Writing at 0x([0-9a-f]+)")
OTHER_CHIP = re.compile(r"This chip is (\S+), not ")
CHIP_VERSION = re.compile(r"requires chip revision .*?\(this chip is revision (v[\d.]+)\)")
NO_ANSWER = "Failed to connect to "
NOT_INTACT = ("MD5 of file does not match data in flash", "the written flash region is empty")

# An entry in ESP-IDF's partition table: magic, type, subtype, offset, size, name, flags
PARTITION = struct.Struct("<2sBBII16sI")
PARTITION_MAGIC = b"\xaa\x50"
NVS = (1, 2)  # type and subtype


class FlashError(Exception):
    """Why the board wasn't flashed, for the user. `reason` is for the app, which says more about
    some of them, and `found` is the chip, if that's the reason."""

    def __init__(self, message: str, reason: str = "failed", found: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason
        self.found = found


def ports() -> list[str]:
    return [p.device for p in list_ports.comports() if (p.vid, p.pid) == USB_IDS]


def find_port(wanted: str | None) -> str:
    """The board's port. Doesn't open any: that restarts what's behind it."""
    found = ports()
    if wanted:
        found = [port for port in found if port == wanted]
    if not found:
        raise FlashError("No board found. Is it plugged into its USB TO UART port?", "lost")
    if len(found) > 1:
        raise FlashError(
            f"Found more than one device: {', '.join(found)}. Unplug the others, or choose one "
            "with --port."
        )
    return found[0]


def nvs(partition_table: bytes) -> tuple[int, int]:
    """Offset and size of the partition where the board stores its rotation."""
    for start in range(0, len(partition_table) - PARTITION.size + 1, PARTITION.size):
        magic, kind, subtype, offset, size, *_ = PARTITION.unpack_from(partition_table, start)
        if magic == PARTITION_MAGIC and (kind, subtype) == NVS:
            return offset, size
    raise FlashError("The partition table has no nvs.")


def files_to_write(build: Path, plan: dict, blank: Path) -> dict[int, Path]:
    """The files by their address, in the order they're written in."""
    files = {int(address, 16): build / name for address, name in plan["flash_files"].items()}
    # On a new board, this has something of the demo's. On ours it's the rotation, which the helper
    # sends again: without it, a board that freezes while it's turned works again. As a file, so
    # that it isn't erased before the chip was checked.
    address, size = nvs((build / plan["partition-table"]["file"]).read_bytes())
    blank.write_bytes(b"\xff" * size)
    files[address] = blank
    return dict(sorted(files.items()))


def percent_at(address: int, sizes: dict[int, int]) -> int:
    done = sum(min(max(address - start, 0), size) for start, size in sizes.items())
    return 100 * done // sum(sizes.values())


def error(log: str, port: str) -> FlashError:
    text = " ".join(log.split())
    if match := OTHER_CHIP.search(text):
        return FlashError(f"That isn't a sidebox: it has an {match[1]}.", "other_chip", match[1])
    if match := CHIP_VERSION.search(text):
        found = f"ESP32-P4 {match[1]}"
        return FlashError(f"This firmware isn't for the board's chip ({found}).", "version", found)
    if port not in ports():
        return FlashError("Lost the board. Plug it in again and start over.", "lost")
    if NO_ANSWER in text:
        return FlashError(
            "The board didn't answer. Hold BOOT, press and release RESET, release BOOT, and try "
            "again.",
            "no_answer",
        )
    if any(sign in text for sign in NOT_INTACT):
        return FlashError("The firmware didn't arrive intact. Try again.", "not_intact")
    return FlashError("The installation didn't finish. Try again.")


def write_flash(plan: dict, port: str, files: dict[int, Path]) -> list[str]:
    """What to call esptool with."""
    settings = {f"--{name.replace('_', '-')}": to for name, to in plan["flash_settings"].items()}
    return [
        *("--chip", plan["extra_esptool_args"]["chip"], "--port", port, "--baud", str(BAUD)),
        "write-flash",
        *(part for setting in settings.items() for part in setting),
        *(part for address, file in files.items() for part in (hex(address), str(file))),
    ]


def run_esptool(arguments: list[str], cwd: str) -> subprocess.Popen:
    # Without our environment: it can have settings for esptool, or make it print colors
    return subprocess.Popen(
        [*ESPTOOL, *arguments],
        cwd=cwd,
        env={},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
    )


def flash(build: Path, port: str, output: Output) -> None:
    plan = json.loads((build / PLAN).read_text())
    log = ""
    shown = None
    output.show(f"Checking the board on {port}...", phase="checking")
    with tempfile.TemporaryDirectory() as folder:
        files = files_to_write(build, plan, Path(folder, "blank.bin"))
        sizes = {address: file.stat().st_size for address, file in files.items()}
        with run_esptool(write_flash(plan, port, files), folder) as esptool:
            for line in esptool.stdout:
                log += line
                match = WRITING.search(line)
                if match and (percent := percent_at(int(match[1], 16), sizes)) != shown:
                    output.show(f"Installing: {percent}%", phase="installing", percent=percent)
                    shown = percent
    if shown is not None:
        output.show("")
    if esptool.returncode:
        problem = error(log, port)
        problem.add_note(log)
        raise problem


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Install sidebox's firmware over the board's UART port"
    )
    parser.add_argument("--build", type=Path, default=BUILD, help=f"default: {BUILD}")
    parser.add_argument("--port", help="the board's serial port (default: find it by its USB IDs)")
    parser.add_argument("--json", action="store_true", help="report progress as JSON lines")
    args = parser.parse_args()
    output = Output(args.json)
    build = args.build.resolve()
    try:
        read_image(build / IMAGE.name)
        flash(build, find_port(args.port), output)
    except (FlashError, UpdateError, OSError) as e:
        details = "".join(getattr(e, "__notes__", []))
        if args.json:
            reason, found = getattr(e, "reason", "failed"), getattr(e, "found", None)
            output.show("", error=str(e), reason=reason, found=found, details=details)
            sys.exit(1)
        sys.exit(f"{details}\n{e}".strip())
    output.show("Done. Plug the cable into the board's USB OTG port.")


if __name__ == "__main__":
    main()
