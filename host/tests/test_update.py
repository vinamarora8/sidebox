"""The updater with a fake USB link, clock and login item."""

import json
import subprocess
import sys
from types import SimpleNamespace

import pytest
from sidebox_host import update
from sidebox_host.layout import Layout
from sidebox_host.link import LinkError

HASH = bytes(range(32))


class Link:
    connected = False
    outcome = "success"
    received = b""
    reply = None
    trial = False

    def connect(self):
        self.connected = not (self.received and self.outcome == "gone")
        return self.connected

    def close(self):
        self.connected = False

    def send(self, topic, **fields):
        if topic == "layout":
            assert "rotation" not in fields
        if topic != "firmware.status":
            return
        old = {"version": "abc"} if self.outcome == "legacy" else {"hash": "a" * 64}
        status = {"action": topic, "slot": "ota_0", "trial": False, **old}
        if self.received and not (self.trial and self.outcome in ("rollback", "legacy")):
            status = {"action": topic, "slot": "ota_1", "trial": not self.trial, "hash": HASH.hex()}
            self.trial = True
        self.reply = status

    def send_blob(self, topic, data, *, offset, size):
        assert topic == "firmware.chunk" and offset == len(self.received)
        assert len(data) == min(update.CHUNK, size - offset)
        if self.outcome == "lost" and offset:
            raise LinkError("unplugged")
        self.received += data
        self.reply = {"action": "firmware.progress", "received": len(self.received)}
        if self.outcome == "refused":
            self.reply = {"action": "firmware.error", "message": "ESP_ERR_OTA_VALIDATE_FAILED"}

    def receive(self):
        reply, self.reply = self.reply, None
        if reply:
            return [reply]
        if self.received and not self.trial:
            raise LinkError("restarting")
        return []


@pytest.fixture
def board(tmp_path, monkeypatch):
    image = bytearray(update.CHUNK * 2)
    image[32:36] = b"\x32\x54\xcd\xab"
    image[80:87] = b"sidebox"
    image[176:208] = HASH
    file = tmp_path / "sidebox.bin"
    file.write_bytes(image)
    assert update.image_hash(update.read_image(file)) == HASH.hex()

    link = Link()
    calls = []

    def login(command, **kwargs):
        calls.append(command[1:])
        return subprocess.CompletedProcess(command, 0, stdout="resume-dev\n")

    now = 0.0

    def sleep(seconds):
        nonlocal now
        now += seconds

    monkeypatch.setattr(update, "time", SimpleNamespace(monotonic=lambda: now, sleep=sleep))
    monkeypatch.setattr(update, "Link", lambda port: link)
    monkeypatch.setattr(update, "Layout", lambda: Layout(tmp_path / "layout.json"))
    monkeypatch.setattr(update.subprocess, "run", login)
    monkeypatch.setattr(sys, "argv", ["update", str(file), "--json"])
    yield link
    assert not link.connected
    assert calls == [["stop", "--for-update"], ["resume-dev"]]


def test_update(board, capsys, tmp_path):
    update.main()
    assert board.received == (tmp_path / "sidebox.bin").read_bytes()
    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [
        {"phase": "sending", "percent": 50},
        {"phase": "sending", "percent": 100},
        {"phase": "restarting"},
        {"phase": "checking"},
    ]


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        ("refused", "refused"),
        ("lost", "Lost the board"),
        ("rollback", "went back"),
        ("legacy", "went back"),
        ("gone", "didn't come back"),
    ],
)
def test_failure(board, outcome, reason, capsys):
    board.outcome = outcome
    with pytest.raises(SystemExit) as error:
        update.main()
    assert error.value.code == 1
    message = json.loads(capsys.readouterr().out.splitlines()[-1])["error"]
    assert reason in message
    assert "README" not in message and "idf.py" not in message


def test_app_exited(board, monkeypatch):
    def broken(*args, **kwargs):
        raise BrokenPipeError

    monkeypatch.setattr(update, "print", broken, raising=False)
    update.main()
    assert board.trial


def test_terminal(board, capsys):
    sys.argv.pop()
    update.main()
    text = capsys.readouterr().out
    assert "Sending: 100%" in text and f"Done: the board runs {HASH.hex()[:12]}" in text
