# Macros

Buttons that each do one thing on the Mac.

- **Microphone:** mutes the Mac's default input device. The button follows changes made on the Mac right away. It does nothing without a microphone, or with one that can't be muted.
- **Keep awake:** while it's on, the Mac doesn't go to sleep or turn off its screen by itself. Closing the lid still puts it to sleep. It turns off when the helper restarts.
- **Screenshot:** opens the screenshot toolbar, like Cmd-Shift-5.
- **Lock:** locks the screen. It isn't in the default layout: drag it onto the screen in the Mac app, or put it in [the layout file](../../docs/protocol.md#layout) by hand.

## What it needs

Nothing.

## Settings

None.

## Protocol

This part is for working on the code. What the files in this folder are for is in [`widgets/README.md`](../README.md), and what all features share in [`docs/protocol.md`](../../docs/protocol.md).

### Widgets

| `type` | `id` | `w` x `h` |
|---|---|---|
| `macro` | `mic`, `awake`, `screenshot` or `lock` | 112x112 |

The `id` is the same one as in `macro.run`.

### Actions

| Action | Params | Effect |
|---|---|---|
| `macro.run` | `id`: `"mic"` or `"awake"`. `on`: bool | Mute or unmute the microphone, or keep the Mac awake or let it sleep again |
| `macro.run` | `id`: `"screenshot"` or `"lock"` | Open the screenshot toolbar, or lock the screen |

How the Mac does it is in [`provider.py`](provider.py).

### Topics

#### `macro.state`

The macros that have an on and an off. Sent on every change and at least once a second.

```json
{"topic": "macro.state", "mic": false, "awake": true}
```

- `mic`: true while the microphone is muted. The helper polls it every 100ms.
- `awake`: true while the helper keeps the Mac awake.
- `null` when the Mac can't turn it on and off: `mic`, when there's no microphone that can be muted.
