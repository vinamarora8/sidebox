<!-- Not claude.md: macOS ignores case in file names, so agents would read that as a CLAUDE.md -->

# Claude usage

How much of your Claude plan is left, with a bar for each limit: the session, the week, and the week for Fable. The white mark on a bar is the pace: what would be left if you spread your usage evenly over the limit's window (5 hours for the session, 7 days for the others).

## What it needs

Claude Code 2.1.273 or newer, logged in with `/login`. The helper never sees your credentials.

The helper asks Claude Code for its `/usage` report every 5 minutes, which takes ~2 seconds and doesn't use up any of the plan.

## Settings

| In the Mac app | In the [layout file](../protocol.md#layout) | Default | What it does |
|---|---|---|---|
| **Show usage consumed** | `show_used` | `false` | `true` shows how much of each limit you've used, instead of how much is left. The pace is then what you would have used |

## Protocol

This part is for working on the code. What all features share is in [`docs/protocol.md`](../protocol.md).

### Widgets

| `type` | `w` x `h` |
|---|---|
| `claude` | 252x182 |

### Actions

None.

### Topics

#### `claude.usage`

The percentages for the bars. Each Claude widget gets its own, on every change of what it should show.

```json
{"topic": "claude.usage", "widget": "claude", "session": 58, "weekly": 39, "fable": null,
 "pace": {"session": 40, "weekly": 52, "fable": null}}
```

- `widget`: the name of the widget.
- `session`, `weekly`, `fable`: percent left of each limit, 0..100.
- `null` when the Mac doesn't know: not fetched yet, no such limit on the plan, or an hour of failed fetches (logged out, offline, ...). The board shows an empty bar and no number.
- `pace`: percent left of each limit's window, 0..100. `null` when the Mac doesn't know when the limit resets; the board then shows no pace bar.
- With `show_used` in the widget's [settings](#settings), all of these are the other way around: percent used, and percent of the window that has passed. The board shows them in the same way, so it doesn't get to know which ones they are.
