// Frame constants for the board <-> Mac protocol. The protocol itself (framing, every topic and
// action) is documented in docs/protocol.md.
#pragma once

#define PROTO_MAGIC0 0xA5
#define PROTO_MAGIC1 0x5A

#define PROTO_JSON 0x01 // payload: JSON object
#define PROTO_BLOB 0x02 // payload: hdr_len:u32le, JSON header, binary data

#define PROTO_HDR_LEN      7 // magic (2) + type (1) + len (4)
#define PROTO_JSON_MAX_LEN 4096
#define PROTO_BLOB_MAX_LEN (1024 * 1024)
