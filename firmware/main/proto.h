// Wire protocol between the Mac helper (host/sidebox_host.py) and the board, over the USB OTG
// port (CDC serial). Keep in sync with the helper.
//
//   frame := MAGIC0 MAGIC1 type:u8 len:u32le payload[len]
//
//   PROTO_STATE  payload: UTF-8 JSON, sent on every change and at least once a second:
//                  {"active": true, "playing": true, "title": "...", "artist": "...",
//                   "album": "...", "duration_ms": 215000, "position_ms": 12345}
//                {"active": false} when Spotify isn't running or has nothing loaded.
//   PROTO_ART    payload: w:u16le h:u16le bg:u32le (0x00RRGGBB) pixels[w*h] (RGB565 little-endian)
//                Sent when the album art changes (and right after the helper connects).
#pragma once

#define PROTO_MAGIC0 0xA5
#define PROTO_MAGIC1 0x5A

#define PROTO_STATE 0x01
#define PROTO_ART   0x02

#define PROTO_STATE_MAX_LEN 4096
#define PROTO_ART_MAX_SIDE  480
#define PROTO_ART_HDR_LEN   8
#define PROTO_ART_MAX_LEN   (PROTO_ART_HDR_LEN + PROTO_ART_MAX_SIDE * PROTO_ART_MAX_SIDE * 2)
