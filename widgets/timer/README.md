# Focus timer

A button that counts down. A tap starts it: the button then shows the minutes that are left, with a ring that runs down. When the time is up, the Mac plays a sound once, and the button stays white until you tap it. A tap while it runs stops it.

Every timer on the screen runs on its own. It goes on when you move it, and stops when you take it off the screen, or when the helper restarts.

## What it needs

Nothing. You only hear the sound if the Mac isn't muted.

## Settings

| In the Mac app | In the [layout file](../../docs/protocol.md#layout) | Default | What it does |
|---|---|---|---|
| **Length** | `minutes` | `"25"` | How long it runs: `"5"`, `"15"`, `"45"` or `"60"` minutes. Anything else is 25. A timer that's already running keeps its length |

## Protocol

This part is for working on the code. What the files in this folder are for is in [`widgets/README.md`](../README.md), and what all features share in [`docs/protocol.md`](../../docs/protocol.md).

### Widgets

| `type` | `w` x `h` |
|---|---|
| `timer` | 112x112 |

### Actions

| Action | Params | Effect |
|---|---|---|
| `timer.toggle` | | Start the timer, or put it back to idle if it runs or its time is up |

The board shows what it did once the Mac has answered, since it doesn't know how long the timer runs.

### Topics

#### `timer.state`

How much time is left. Each timer gets its own, on every change of what it should show.

```json
{"topic": "timer.state", "widget": "timer-2", "minutes": 10, "percent": 40}
```

- `widget`: the name of the timer.
- `minutes`: how many are left, rounded up. 0 when the time is up.
- `percent`: how much of its length is left, for the ring. Rounded up too, 0..100.
- Both are `null` while the timer is idle.
