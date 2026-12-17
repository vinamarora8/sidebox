# Clock

The Mac's time, with the day and the date under it.

## What it needs

Nothing.

## Settings

None.

## Protocol

This part is for working on the code. What the files in this folder are for is in [`widgets/README.md`](../README.md), and what all features share in [`docs/protocol.md`](../../docs/protocol.md).

### Widgets

| `type` | `w` x `h` |
|---|---|
| `clock` | 252x182 |

### Actions

None.

### Topics

#### `clock`

Sent every second. It doubles as the [heartbeat](../../docs/protocol.md#heartbeat).

```json
{"topic": "clock", "unix": 1797300000, "utc_offset": -18000}
```

- `unix`: seconds since the epoch.
- `utc_offset`: the Mac's local offset from UTC, in seconds.
