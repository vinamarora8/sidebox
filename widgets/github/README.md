# GitHub

A button with how many GitHub notifications you have, as two badges. You choose what each one counts, and its color. A tap opens them in the browser.

## What it needs

GitHub's command line tool `gh` (`brew install gh`), logged in with `gh auth login`. The helper never sees your credentials.

The helper asks GitHub for the numbers once a minute (for all GitHub buttons), through `gh`. So they can be that far behind.

## Settings

| In the Mac app | In the [layout file](../../docs/protocol.md#layout) | Default | What it does |
|---|---|---|---|
| **Top right:** Show | `top_shows` | `"unread"` | What the badge counts: `"all"`, `"read"` or `"unread"`. `"off"` turns it off |
| **Top right:** Color | `top_color` | `"red"` | `"red"`, `"orange"`, `"yellow"`, `"green"`, `"teal"`, `"blue"`, `"purple"` or `"pink"` |
| **Bottom right:** Show | `bottom_shows` | `"read"` | Like for the top one |
| **Bottom right:** Color | `bottom_color` | `"yellow"` | Like for the top one |

"Read" are the ones that you have read, but not marked as done. "All" are these and the unread ones together: everything in the inbox. A badge is only there if there's something to count.

## Protocol

This part is for working on the code. What the files in this folder are for is in [`widgets/README.md`](../README.md), and what all features share in [`docs/protocol.md`](../../docs/protocol.md).

### Widgets

| `type` | `w` x `h` |
|---|---|
| `github` | 112x112 |

### Actions

| Action | Params | Effect |
|---|---|---|
| `github.open` | | Open the GitHub notifications page in the browser |

### Topics

#### `github.notifications`

The two badges. Each GitHub button gets its own, on every change of what it should show.

```json
{"topic": "github.notifications", "widget": "github-2", "top": 2, "top_color": "red", "bottom": 6, "bottom_color": "yellow"}
```

- `widget`: the name of the button.
- `top`, `bottom`: the numbers on the badges in the top right and the bottom right corner. Both are `null` when the Mac doesn't know: not fetched yet, or 10 minutes of failed fetches (logged out, offline, ...). One is also `null` while its badge is turned off. The board shows no badge then, like for 0.
- `top_color`, `bottom_color`: their colors, by the names in the [settings](#settings). The board knows what they look like.
