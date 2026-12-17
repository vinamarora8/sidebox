# GitHub

A button with how many GitHub notifications you have, as two badges: unread (red), and read but not done (yellow). A tap opens them in the browser.

## What it needs

GitHub's command line tool `gh` (`brew install gh`), logged in with `gh auth login`. The helper never sees your credentials.

The helper asks GitHub for the numbers once a minute (for all GitHub buttons), through `gh`. So they can be that far behind.

## Settings

| In the Mac app | In the [layout file](../../docs/protocol.md#layout) | Default | What it does |
|---|---|---|---|
| **Show a badge for:** Unread | `show_unread` | `true` | `false` turns the red badge off |
| **Show a badge for:** Read, but not done | `show_read` | `true` | `false` turns the yellow badge off |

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

What's in the GitHub inbox, for the badges. Each GitHub button gets its own, on every change of what it should show.

```json
{"topic": "github.notifications", "widget": "github-2", "unread": 2, "read": null}
```

- `widget`: the name of the button.
- `unread`: how many are unread.
- `read`: how many are read, but not done.
- Both are `null` when the Mac doesn't know: not fetched yet, or 10 minutes of failed fetches (logged out, offline, ...). One is also `null` while its badge is turned off in the button's [settings](#settings). The board shows no badge then, like for 0.
