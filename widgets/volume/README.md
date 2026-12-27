# Volume

The Mac's output volume, as three widgets: a rail to drag, a mute button, and a volume button that does both in one place.

- The level moves by how far your finger moves, so a stray touch on the rail never jumps the volume.
- Moving the level unmutes, like the slider in the menu bar.
- The volume button mutes with a tap. Press it and drag up or down, or hold it still, and it stretches into a slider over the other widgets. It closes by itself. While it's closed, a ring shows the level.
- All of them follow changes made on the Mac (volume keys, menu bar) right away.

## What it needs

No permission, but an output with a volume control. With one that has none (e.g. some HDMI and USB outputs), the rail is empty and the buttons are greyed out. They do nothing until the Mac uses another output.

## Settings

None.

## Protocol

This part is for working on the code. What the files in this folder are for is in [`widgets/README.md`](../README.md), and what all features share in [`docs/protocol.md`](../../docs/protocol.md).

### Widgets

| `type` | `w` x `h` |
|---|---|
| `rail` | 112x532 |
| `mute` | 112x112 |
| `volume` | 112x112 |

### Actions

| Action | Params | Effect |
|---|---|---|
| `volume.set` | `level`: 0..100 | Set the output volume, and unmute |
| `volume.mute` | `muted`: bool | Mute or unmute the output |

While the volume rail or the volume button is dragged, the board sends at most ~10 `volume.set` a second, and the final level on release. If the [layout](../../docs/protocol.md#layout) changes during a drag, it ends at the level it had.

### Topics

#### `volume.state`

Sent on every change and at least once a second. The helper polls the volume every 100ms.

```json
{"topic": "volume.state", "available": true, "level": 44, "muted": false}
```

- `available`: false when the output device has no volume control; then the other fields are absent, and the board shows an empty rail and greyed out buttons.
- `level`: 0..100. It is kept while muted.
