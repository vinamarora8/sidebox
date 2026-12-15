# Board ↔ Mac protocol

The board and the Mac helper talk over the board's **USB OTG** port, which shows up on the Mac as a serial port named `sidebox`. This doc is the single source of truth: change it in the same PR as the code on both sides.

## Framing

Every message is a frame:

```
frame := 0xA5 0x5A  type:u8  len:u32le  payload[len]
```

| `type` | Payload | Direction |
|---|---|---|
| `0x01` JSON | A UTF-8 JSON object (max 4 KiB) | both |
| `0x02` BLOB | `hdr_len:u32le`, a JSON header (`hdr_len` bytes), then binary data (max 1 MiB in all) | Mac → board |

- **Mac → board** messages carry a `"topic"`: `{"topic": "spotify.state", ...}`. A BLOB's header carries the topic, the binary data is e.g. pixels.
- **Board → Mac** messages carry an `"action"`: `{"action": "spotify.next"}`, plus any parameters.
- Topics and actions are namespaced by feature (`spotify.*`). Each feature's topics are handled by its views on the board (`ui/views/<feature>.c`) and its actions by one helper provider (`host/sidebox_host/providers/<feature>.py`). The exception is `firmware.*`, which is about the board itself: see [Firmware updates](#firmware-updates).
- When the helper (re)connects it resends every topic's current value, so the board never has to ask.

Implementations: `firmware/main/link.c` (board), `host/sidebox_host/protocol.py` (Mac).

## Topics (Mac → board)

### `clock`

Sent every second. It doubles as the heartbeat: the board shows "Waiting for the Mac" after 5s without any message.

```json
{"topic": "clock", "unix": 1797300000, "utc_offset": -18000}
```

- `unix`: seconds since the epoch.
- `utc_offset`: the Mac's local offset from UTC, in seconds.

### `spotify.state`

Sent on every change and at least once a second.

```json
{"topic": "spotify.state", "active": true, "playing": true, "title": "...", "artist": "...",
 "duration_ms": 215000, "position_ms": 12345}
```

- `active`: false when Spotify isn't running or has nothing loaded (then the other fields are absent).
- Text is ASCII only for now (the board's fonts don't cover more); the helper folds accents.

### `spotify.art` (BLOB)

Sent when the album art changes.

```json
{"topic": "spotify.art", "w": 252, "h": 252, "format": "rgb565"}
```

- Data: `w*h` RGB565 pixels, little-endian. The board shows them unscaled, so the helper sends the size the view expects (`ART_SIDE` in `ui/views/now_playing.c`).

### `spotify.backdrop` (BLOB)

Sent when the album art changes, right after `spotify.art`: the same cover, blurred and darkened to go behind everything.

```json
{"topic": "spotify.backdrop", "w": 720, "h": 720, "format": "rgb565"}
```

- Data: as in `spotify.art`, at the size of the whole screen (1,036,800 bytes, which just fits in the 1 MiB a BLOB may have).
- The look comes from `.backdrop` in `design/style.css`. The helper renders it (`host/sidebox_host/artwork.py`), including the dithering that keeps the gradients smooth in 16-bit color. The board shows the pixels as they are.

### `claude.usage`

Sent on every change.

```json
{"topic": "claude.usage", "session": 58, "weekly": 39, "fable": null,
 "pace": {"session": 40, "weekly": 52, "fable": null}}
```

- `session`, `weekly`, `fable`: percent left of each Claude plan limit, 0..100.
- `null` when the Mac doesn't know: not fetched yet, no such limit on the plan, or an hour of failed fetches (logged out, offline, ...). The board shows an empty bar and no number.
- `pace`: percent of each limit's window (5 hours for `session`, 7 days for the others) left, 0..100. It's what would be left of the limit if usage were spread evenly. `null` when the Mac doesn't know when the limit resets; the board then shows no pace bar.

### `volume.state`

The Mac's output volume. Sent on every change and at least once a second. The helper polls it every 100ms, so changes made on the Mac (volume keys, menu bar) show up right away.

```json
{"topic": "volume.state", "available": true, "level": 44, "muted": false}
```

- `available`: false when the output device has no volume control (e.g. some HDMI and USB outputs); then the other fields are absent.
- `level`: 0..100. It is kept while muted.

### `macro.state`

The macros that have an on and an off. Sent on every change and at least once a second.

```json
{"topic": "macro.state", "mic": false, "focus": null}
```

- `mic`: true while the Mac's microphone (the default input device) is muted. The helper polls it every 100ms, so a change made on the Mac shows up right away.
- `focus`: true while do not disturb is on. It's what the board last asked for: macOS doesn't let the helper read it, so a change made on the Mac doesn't show up.
- `null` when the Mac can't turn it on and off: no microphone or one without a mute, or the shortcuts for do not disturb don't exist (see the README). The button then does nothing.

## Actions (board → Mac)

| Action | Params | Effect |
|---|---|---|
| `spotify.play_pause` | | Toggle playback in Spotify |
| `spotify.next` | | Next track |
| `spotify.prev` | | Restart the track, or go to the previous one in its first 3s |
| `volume.set` | `level`: 0..100 | Set the output volume, and unmute (like the menu bar slider) |
| `volume.mute` | `muted`: bool | Mute or unmute the output |
| `macro.run` | `id`: `"mic"` or `"focus"`. `on`: bool | Mute or unmute the microphone, or turn do not disturb on or off |
| `macro.run` | `id`: `"screenshot"` or `"lock"` | Open the screenshot toolbar (like Cmd-Shift-5), or lock the screen |

While the volume rail is dragged, the board sends at most ~10 `volume.set` a second, and the final level on release.

## Firmware updates

`firmware.*` messages don't go to a view or a provider. On the board they are handled by `firmware/main/update.c`, and on the Mac by the `sidebox-otg-update` command (`host/sidebox_host/update.py`), which takes the helper's place on the link during an update.

The flash has two app slots. An update is written into the one that isn't running, and then the board restarts into it.

| Mac → board | Fields | Board's reply |
|---|---|---|
| `firmware.status` | | `firmware.status` |
| `firmware.chunk` (BLOB) | `offset`: where this chunk goes in the image. `size`: of the whole image, in bytes | `firmware.progress` or `firmware.error` |

| Board → Mac | Params |
|---|---|
| `firmware.status` | `version`: of the running firmware. `slot`: the one it runs from, `"ota_0"` or `"ota_1"`. `trial`: true until new firmware has proven that it works (see below) |
| `firmware.progress` | `received`: bytes written so far |
| `firmware.error` | `message`: an ESP-IDF error name, e.g. `"ESP_ERR_OTA_VALIDATE_FAILED"` |

- Chunks go in order, one at a time: the Mac waits for the reply before it sends the next. It sends 64 KiB per chunk, which is what the flash erases fastest.
- A chunk at offset 0 starts a new update, also when the last one was never finished.
- The reply to the last chunk comes once the board has checked the whole image (it contains its own hash). The board then restarts into it ~300ms later.
- After an error the board keeps running its current firmware, and the Mac starts over from offset 0.

**Trial:** new firmware has to prove that it works, because broken firmware could also break updating. It does so when the UI has handled messages from the Mac for 10s in a row, with gaps of at most 3s. `firmware.*` messages don't count, so `sidebox-otg-update` sends `clock` every second, like the helper does. If the board restarts before that, for whatever reason, the previous firmware is back. If there's no proof 60s after boot (it hangs, or never connects), the board restarts by itself.

Firmware on trial doesn't accept an update (`ESP_ERR_OTA_ROLLBACK_INVALID_STATE`), since that would overwrite the firmware to go back to.
