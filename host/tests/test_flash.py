"""The flasher with a stand-in for esptool that writes to no board. Never opens a real port."""

import json
import os
import pty
import struct
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from sidebox_host import flash

PORT = "/dev/cu.usbmodem5C0000001"
CHIP_ERROR = "This chip is ESP32-S3, not ESP32-P4. Wrong chip argument?"

# Prints like esptool, since it does that with esptool's own code. It gets the outcome, and then
# what esptool would get
STAND_IN = """
import json, os, sys
from types import SimpleNamespace
import esptool
from esptool.cmds import _get_image_incompatibility
from esptool.logger import log
from esptool.util import FatalError

outcome, *arguments = sys.argv[1:]
pairs = arguments[arguments.index("--flash-size") + 2:]
pairs = zip(pairs[::2], pairs[1::2])
files = [(int(address, 16), open(file, "rb").read()) for address, file in pairs]
with open(__file__ + ".json", "w") as f:
    json.dump({"arguments": arguments, "environment": dict(os.environ),
               "blank": [address for address, data in files if set(data) == {255}]}, f)

def main():
    if outcome == "version":
        chip = SimpleNamespace(IMAGE_CHIP_ID=18, CHIP_NAME="ESP32-P4")
        chip.get_chip_revision = lambda: 301
        image = SimpleNamespace(chip_id=18, max_rev_full=199, min_rev_full=0, min_rev=0)
        raise FatalError(_get_image_incompatibility(chip, image, "bootloader.bin"))
    if outcome not in ("success", "not_intact", "failed"):
        raise FatalError(outcome)
    for address, data in files:
        with log.progress(total=len(data), unit="B") as progress:
            for half in (1, 2):
                at = address + len(data) * half // 2
                progress.update(advance=len(data) // 2, description=f"Writing at {at:#010x}")
        if outcome == "failed":
            raise StopIteration
        if outcome == "not_intact":
            raise FatalError("MD5 of file does not match data in flash!")
        log.print("Hash of data verified.")

esptool.main = main
esptool._main()
"""


def partition(kind: int, subtype: int, offset: int, size: int, name: bytes) -> bytes:
    return struct.pack("<2sBBII16sI", b"\xaa\x50", kind, subtype, offset, size, name, 0)


@pytest.fixture
def build(tmp_path):
    """The files that `idf.py build` makes, only smaller."""
    folder = tmp_path / "build"
    (folder / "bootloader").mkdir(parents=True)
    (folder / "partition_table").mkdir()
    app = bytearray(12000)
    app[32:36] = b"\x32\x54\xcd\xab"
    app[80:87] = b"sidebox"
    (folder / "sidebox.bin").write_bytes(app)
    (folder / "bootloader/bootloader.bin").write_bytes(bytes(2000))
    (folder / "partition_table/partition-table.bin").write_bytes(
        partition(1, 2, 0x9000, 4000, b"nvs") + partition(0, 16, 0x20000, 0x400000, b"ota_0")
    )
    plan = {
        "flash_settings": {"flash_mode": "dio", "flash_freq": "40m", "flash_size": "16MB"},
        "flash_files": {
            "0x20000": "sidebox.bin",
            "0x2000": "bootloader/bootloader.bin",
            "0x8000": "partition_table/partition-table.bin",
        },
        "partition-table": {"file": "partition_table/partition-table.bin"},
        "extra_esptool_args": {"chip": "esp32p4"},
    }
    (folder / "flasher_args.json").write_text(json.dumps(plan))
    return folder


@pytest.fixture
def board(build, tmp_path, monkeypatch):
    stand_in = tmp_path / "stand_in.py"
    stand_in.write_text(STAND_IN)
    board = SimpleNamespace(ports=[PORT], arguments=["flash", "--json", "--build", str(build)])
    board.saw = lambda: json.loads(Path(f"{stand_in}.json").read_text())

    def has(outcome):
        monkeypatch.setattr(flash, "ESPTOOL", [sys.executable, "-u", str(stand_in), outcome])

    board.has = has
    has("success")
    monkeypatch.setattr(flash, "ports", lambda: board.ports)
    monkeypatch.setattr(sys, "argv", board.arguments)
    return board


def events(capsys) -> list[dict]:
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def failure(capsys) -> dict:
    with pytest.raises(SystemExit) as error:
        flash.main()
    assert error.value.code == 1
    return events(capsys)[-1]


def test_flash(board, build, capsys, monkeypatch):
    monkeypatch.setenv("ESPTOOL_BAUD", "1")
    monkeypatch.setenv("FORCE_COLOR", "1")
    flash.main()

    shown = events(capsys)
    assert shown[0] == {"phase": "checking"}
    assert all(event["phase"] == "installing" for event in shown[1:])
    percents = [event["percent"] for event in shown[1:]]
    assert len(percents) > 4 and percents == sorted(set(percents)) and percents[-1] == 100

    saw = board.saw()
    assert not {"ESPTOOL_BAUD", "FORCE_COLOR"} & saw["environment"].keys()
    command = " ".join(saw["arguments"])
    assert command.startswith(f"--chip esp32p4 --port {PORT} --baud 460800 write-flash ")
    assert "--flash-mode dio --flash-freq 40m --flash-size 16MB" in command
    assert f"0x2000 {build}/bootloader/bootloader.bin 0x8000 " in command
    assert command.endswith(f" 0x20000 {build}/sidebox.bin")
    assert saw["blank"] == [0x9000]  # the rotation


@pytest.mark.parametrize(
    ("outcome", "reason", "found"),
    [
        (CHIP_ERROR, "other_chip", "ESP32-S3"),
        ("version", "version", "ESP32-P4 v3.1"),
        ("Failed to connect to ESP32-P4: No serial data received.", "no_answer", None),
        ("not_intact", "not_intact", None),
        ("failed", "failed", None),
    ],
)
def test_failure(board, outcome, reason, found, capsys):
    board.has(outcome)
    event = failure(capsys)
    assert (event["reason"], event["found"]) == (reason, found)
    assert event["error"] and "atal error" in event["details"]


def test_unplugged_while_writing(board, capsys, monkeypatch):
    board.has("failed")
    left = iter([[PORT], []])
    monkeypatch.setattr(flash, "ports", lambda: next(left))
    assert failure(capsys)["reason"] == "lost"


def test_board_is_gone_or_another_one(board, capsys):
    board.arguments += ["--port", PORT]
    board.ports = ["/dev/cu.usbmodem5C0000002"]
    assert failure(capsys)["reason"] == "lost"


def test_two_boards(board, capsys):
    board.ports = [PORT, "/dev/cu.usbmodem5C0000002"]
    assert "more than one" in failure(capsys)["error"]
    board.arguments += ["--port", PORT]
    flash.main()
    assert PORT in board.saw()["arguments"]


def test_not_built(board, build, capsys):
    (build / "sidebox.bin").unlink()
    assert "idf.py -C firmware build" in failure(capsys)["error"]


def test_terminal(board, capsys):
    board.arguments.remove("--json")
    flash.main()
    text = capsys.readouterr().out
    assert "Installing: 100%" in text and "USB OTG" in text

    board.has(CHIP_ERROR)
    with pytest.raises(SystemExit) as error:
        flash.main()
    assert CHIP_ERROR in error.value.code and "it has an ESP32-S3" in error.value.code


def test_only_finds_the_boards_usb_chip(monkeypatch):
    devices = [
        SimpleNamespace(device="/dev/cu.debug-console", vid=None, pid=None),
        SimpleNamespace(device="/dev/cu.usbmodem1234561", vid=0x303A, pid=0x4001),  # its OTG port
        SimpleNamespace(device=PORT, vid=0x1A86, pid=0x55D3),
    ]
    monkeypatch.setattr(flash.list_ports, "comports", lambda: devices)
    assert flash.find_port(None) == PORT


def test_real_esptool(build, capsys, monkeypatch):
    """What we call it with is right, and it says what we expect if nothing answers."""
    ours, theirs = pty.openpty()
    threading.Thread(target=drain, args=(ours,), daemon=True).start()
    port = os.ttyname(theirs)
    monkeypatch.setattr(flash, "ports", lambda: [port])
    monkeypatch.setattr(flash, "ESPTOOL", [*flash.ESPTOOL, "--connect-attempts", "1"])
    monkeypatch.setattr(sys, "argv", ["flash", "--json", "--build", str(build)])
    assert failure(capsys)["reason"] == "no_answer"


def drain(terminal: int) -> None:
    while os.read(terminal, 4096):
        pass


def test_esptool_still_says_that():
    """The errors that need a board to see: that esptool still has these words."""
    code = "import esptool, pathlib; print(pathlib.Path(esptool.__file__).parent)"
    folder = Path(subprocess.check_output([sys.executable, "-c", code], text=True).strip())
    source = (folder / "cmds.py").read_text() + (folder / "loader.py").read_text()
    for words in ("This chip is {chip_type}, not ", flash.NO_ANSWER, *flash.NOT_INTACT):
        assert words in source
