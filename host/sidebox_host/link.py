"""The USB serial connection to the board (its OTG port, named "sidebox")."""

import logging

import serial
from serial.tools import list_ports

from sidebox_host import protocol

USB_PRODUCT = "sidebox"

log = logging.getLogger(__name__)


class LinkError(Exception):
    """The board went away (unplugged, rebooted, ...)."""


class Link:
    """Sends topics to the board and receives its actions.

    Sending while disconnected is a no-op, so providers don't need to care: they resend
    everything in `on_connect` anyway.
    """

    def __init__(self, port: str | None = None) -> None:
        self.port = port
        self.ser: serial.Serial | None = None
        self.decoder = protocol.Decoder()

    @property
    def connected(self) -> bool:
        return self.ser is not None

    def connect(self) -> bool:
        dev = self.port or next(
            (p.device for p in list_ports.comports() if p.product == USB_PRODUCT), None
        )
        if dev is None:
            return False
        try:
            # exclusive: fails while another helper or an update is talking to the board
            self.ser = serial.Serial(dev, timeout=0, write_timeout=5, exclusive=True)
        except serial.SerialException:
            return False
        self.decoder.reset()
        log.info("connected to sidebox on %s", dev)
        return True

    def close(self) -> None:
        if self.ser is not None:
            self.ser.close()
        self.ser = None

    def send(self, topic: str, **fields) -> None:
        """Send a JSON message: {"topic": topic, **fields}."""
        self._write(protocol.encode_json({"topic": topic, **fields}))

    def send_blob(self, topic: str, data: bytes, **fields) -> None:
        """Send binary data with a JSON header: {"topic": topic, **fields}."""
        self._write(protocol.encode_blob({"topic": topic, **fields}, data))

    def receive(self) -> list[dict]:
        """Messages the board sent since the last call (non-blocking)."""
        if self.ser is None:
            return []
        try:
            return self.decoder.feed(self.ser.read(4096))
        except (serial.SerialException, OSError) as e:
            raise LinkError(e) from e

    def _write(self, frame: bytes) -> None:
        if self.ser is None:
            return
        try:
            self.ser.write(frame)
        except (serial.SerialException, OSError) as e:
            raise LinkError(e) from e
