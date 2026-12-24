"""Frame encoding and decoding for the board <-> Mac protocol (docs/protocol.md)."""

import json
import struct

MAGIC = b"\xa5\x5a"
JSON = 0x01  # payload: JSON object
BLOB = 0x02  # payload: hdr_len:u32le, JSON header, binary data

_HEADER = struct.Struct("<2sBI")  # magic, type, len
HEADER_LEN = _HEADER.size
MAX_JSON_LEN = 32 * 1024  # PROTO_JSON_MAX_LEN in firmware/main/proto.h


def encode_json(msg: dict) -> bytes:
    payload = json.dumps(msg, separators=(",", ":")).encode()
    return _HEADER.pack(MAGIC, JSON, len(payload)) + payload


def encode_blob(header: dict, data: bytes) -> bytes:
    hdr = json.dumps(header, separators=(",", ":")).encode()
    payload = struct.pack("<I", len(hdr)) + hdr + data
    return _HEADER.pack(MAGIC, BLOB, len(payload)) + payload


class Decoder:
    """Turns a stream of bytes from the board into JSON messages."""

    def __init__(self) -> None:
        self.buf = bytearray()

    def reset(self) -> None:
        self.buf.clear()

    def feed(self, data: bytes) -> list[dict]:
        self.buf += data
        messages = []
        while True:
            start = self.buf.find(MAGIC)
            if start < 0:  # no frame start: keep a trailing half of MAGIC, drop the rest
                del self.buf[: len(self.buf) - (self.buf[-1:] == MAGIC[:1])]
                break
            del self.buf[:start]
            if len(self.buf) < _HEADER.size:
                break
            _, kind, n = _HEADER.unpack_from(self.buf)
            if kind != JSON or n > MAX_JSON_LEN:  # not a frame we expect: skip this MAGIC
                del self.buf[: len(MAGIC)]
                continue
            if len(self.buf) < _HEADER.size + n:
                break
            payload = bytes(self.buf[_HEADER.size : _HEADER.size + n])
            del self.buf[: _HEADER.size + n]
            try:
                msg = json.loads(payload)
            except ValueError:
                continue
            if isinstance(msg, dict):
                messages.append(msg)
        return messages
