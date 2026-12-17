# Board ↔ Mac protocol

The board and the Mac helper talk over the board's **USB OTG** port, which shows up on the Mac as a serial port named `sidebox`. This doc is the single source of truth: change it in the same PR as the code on both sides.

What all features share comes first: [framing](#framing), the [layout](#layout) and the [heartbeat](#heartbeat). Then each feature has a section with everything about it: its widgets, their settings, its actions (board → Mac) and its topics (Mac → board). A new one goes after the others, and nothing else in here has to change. [Firmware updates](#firmware-updates) come last.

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
- Both can have a `"widget"`: the `name` that one widget has in the [layout](#layout). A BLOB has it in its header.
  - In a topic, it's the only widget that gets it. Without it every widget of the feature does. If there's none with that name, the topic is dropped: the widget may just have left the screen.
  - In an action, it's the widget that was touched. The board adds it to every action of a widget that has a name, and the helper gives every widget one. So each action has it, besides the params in its feature's section:

    ```json
    {"action": "macro.run", "id": "lock", "widget": "lock-2"}
    ```
- Topics and actions are namespaced by feature (`spotify.*`). Each feature's topics are handled by its widgets on the board (`ui/widgets/<feature>.c`) and its actions by one helper provider (`host/sidebox_host/providers/<feature>.py`). There are two exceptions: [`layout`](#layout) is for the UI as a whole, so `ui/ui.c` handles it on the board and the main loop (`app.py`) on the Mac, and `firmware.*` is about the board itself (see [Firmware updates](#firmware-updates)).
- When the helper (re)connects it resends every topic's current value, so the board never has to ask. It does the same for one feature when a widget of it is added to the [layout](#layout).

Implementations: `firmware/main/link.c` (board), `host/sidebox_host/protocol.py` (Mac).

## `layout`

Where the widgets go, and how the screen is turned. It's the first thing the helper sends when it connects, and it's sent again whenever it changes. The board shows "Waiting for the Mac" until it has one, and forgets it when it restarts (except for `rotation`, see below).

```json
{"topic": "layout", "rotation": 0, "widgets": [
  {"type": "rail", "name": "rail", "x": 24, "y": 24, "w": 112, "h": 532},
  {"type": "clock", "name": "clock", "x": 164, "y": 24, "w": 252, "h": 182},
  {"type": "macro", "id": "mic", "name": "macro-mic", "x": 164, "y": 584, "w": 112, "h": 112},
  {"type": "macro", "id": "mic", "name": "mic-2", "x": 304, "y": 584, "w": 112, "h": 112}
]}
```

- `rotation`: how far the picture is turned, in degrees: 0, 90, 180 or 270. Clockwise, and 0 is how the panel is built in. Positions don't depend on it.
- `type`: which widget. Each feature's section has its types, with their sizes. Only some have an `id`.
- `name`: tells several of the same `type` and `id` apart. Any text, and no two widgets have the same one. The helper always sends it. The board takes a missing one as `""`, which is another name than the one that the helper would send.
- `x`, `y`: its top left corner, in board pixels. The screen is 720x720.
- `w`, `h`: its size, in board pixels.

What the board does with it:

- It builds a widget when it enters the layout, and deletes it when it leaves. Entries in two layouts are the same widget if `type`, `id` and `name` match, and that one is only moved. A new one has nothing to show until it gets its topics.
- Several of the same `type` and `id` work independently. Each gets every topic of its feature, except for the ones that are for another widget (see [Framing](#framing)).
- **Sizes:** every widget has only one size for now, the one in its feature's section. If `w` and `h` say something else, the board logs a warning and shows the widget in its own size anyway, with its top left corner at (`x`, `y`). It may then cover a neighbor, or leave a gap.
- A `type` or `id` that it doesn't know is skipped with a warning, since the Mac may be newer than the firmware. Unknown fields are ignored.
- If a finger is down when the layout changes, that touch is dropped: nothing is tapped, and nothing else happens until the finger lifts. Getting the same layout again changes nothing.
- It doesn't look for overlaps. That's up to the Mac.
- **Rotation:** the display's driver can only turn the picture from the start, so for a new `rotation` the board restarts. It waits until there was no other one for 1s, so a few in a row are one restart. Without the field, or with any other number, the rotation stays as it is. `sidebox-otg-update` leaves it out, since a restart would get in the way of the update.

> [!IMPORTANT]
> The rotation is an exception: it's the only thing that the board stores. It has to know it when it starts, which is before it hears from the Mac. Everything else comes from the Mac every time, and should stay that way.

**Note:** LVGL's log is off in the firmware, so only the simulator prints these warnings.

**The layout file:** the helper takes the layout from `~/Library/Application Support/sidebox/layout.json`, which is this message without its `topic`, plus the widgets' settings. The Mac app in `configurator/` saves to it too. `host/sidebox_host/layout_file.py` has the rules for it. The helper checks the file 10 times a second, so the board follows right after a save.

- Without a file it sends the default layout, `host/sidebox_host/default_layout.json`.
- A file with a mistake is ignored, and the helper's log says why. The board keeps the last good layout, or gets the default one if there hasn't been any since the helper started. Mistakes are: bad JSON, a widget without a `type` or without whole numbers for `x`, `y`, `w` and `h`, one that isn't completely on the screen, two that overlap, a `rotation` other than 0, 90, 180 or 270 (without one it's 0), two with the same `name`, and more than fits in a message (4 KiB, with all the names in it).
- When a widget is added that wasn't in the layout before, the helper resends the current value of all topics of its feature, right after the `layout`. Some are otherwise only sent on a change, so a new widget could stay empty for a long time. A widget that only moves, or gets other settings, isn't a new one. One with another `name` is, like for the board.
- The helper doesn't know which widgets and sizes the board has, so it passes on everything else about a widget as it is, except for its `settings`. Other fields can only be text, whole numbers, booleans or `null`.

**Names:** a widget only needs a `name` in the file if there are several of its kind. Without one (or with `""`), it's named after its kind: its `type`, plus `-` and its `id` if it has one (`clock`, `macro-mic`). These count too, so nothing else can be named `clock` while there's a clock without a name. The helper fills them in for the board and the providers, but never writes them into the file. The Mac app only writes one for a widget that you add there, if its kind's name is taken. So this is a file with two GitHub buttons:

```json
{"widgets": [
  {"type": "github", "x": 444, "y": 584, "w": 112, "h": 112},
  {"type": "github", "name": "github-2", "x": 584, "y": 584, "w": 112, "h": 112}
]}
```

**Settings:** a widget can also have `settings`, an object with anything in it:

```json
{"type": "github", "x": 584, "y": 584, "w": 112, "h": 112, "settings": {"show_read": false}}
```

They stay on the Mac. The helper gives them to the provider that the widget belongs to (`on_settings()` in `providers/base.py`), and the provider then sends the board what to show. If two widgets of a kind can have to show something else, each gets its own topic, with its name in `widget`. Each feature's section has the settings of its widgets.

## Heartbeat

The board shows "Waiting for the Mac" after 5s without any message. The helper sends [`clock`](#clock) every second, which doubles as the heartbeat.

## Clock

| `type` | `w` x `h` |
|---|---|
| `clock` | 252x182 |

### `clock`

Sent every second. It doubles as the [heartbeat](#heartbeat).

```json
{"topic": "clock", "unix": 1797300000, "utc_offset": -18000}
```

- `unix`: seconds since the epoch.
- `utc_offset`: the Mac's local offset from UTC, in seconds.

## Spotify

| `type` | `w` x `h` |
|---|---|
| `player` | 532x322 |

| Action | Params | Effect |
|---|---|---|
| `spotify.play_pause` | | Toggle playback in Spotify. With nothing loaded: open Spotify and go on with the last song, or call that off if it's still opening |
| `spotify.next` | | Next track |
| `spotify.prev` | | Restart the track, or go to the previous one in its first 3s |

### `spotify.state`

Sent on every change and at least once a second.

```json
{"topic": "spotify.state", "active": true, "playing": true, "title": "...", "artist": "...",
 "duration_ms": 215000, "position_ms": 12345}
```

```json
{"topic": "spotify.state", "active": false, "opening": false, "denied": false}
```

- `active`: false when Spotify isn't running or has nothing loaded. The player is then empty, and the other fields are these two:
  - `opening`: true while the helper is opening Spotify to play (see `spotify.play_pause`). The board shows the pause icon meanwhile.
  - `denied`: true when macOS doesn't let the helper control Spotify. The board says so, and its controls do nothing.
- Text is ASCII only for now (the board's fonts don't cover more); the helper folds accents.

### `spotify.art` (BLOB)

Sent when the album art changes, and when `active` turns true again: the board drops the art once it's false.

```json
{"topic": "spotify.art", "w": 252, "h": 252, "format": "rgb565"}
```

- Data: `w*h` RGB565 pixels, little-endian. The board shows them unscaled, so the helper sends the size the player expects (`ART_SIDE` in `ui/widgets/player.c`).

### `spotify.backdrop` (BLOB)

Sent right after `spotify.art`: the same cover, blurred and darkened to go behind everything.

```json
{"topic": "spotify.backdrop", "w": 720, "h": 720, "format": "rgb565"}
```

- Data: as in `spotify.art`, at the size of the whole screen (1,036,800 bytes, which just fits in the 1 MiB a BLOB may have).
- The look comes from `.backdrop` in `design/theme.css`. The helper renders it (`host/sidebox_host/artwork.py`), including the dithering that keeps the gradients smooth in 16-bit color. The board (`ui/backdrop.c`) shows the pixels as they are.

## Claude

| `type` | `w` x `h` |
|---|---|
| `claude` | 252x182 |

| Setting | |
|---|---|
| `show_used` | `true` shows how much of each limit is used, instead of how much is left (see [`claude.usage`](#claudeusage)) |

### `claude.usage`

How much is left of the Claude plan's limits, or how much is used. Each Claude widget gets its own, on every change of what it should show.

```json
{"topic": "claude.usage", "widget": "claude", "session": 58, "weekly": 39, "fable": null,
 "pace": {"session": 40, "weekly": 52, "fable": null}}
```

- `widget`: the name of the widget.
- `session`, `weekly`, `fable`: percent left of each Claude plan limit, 0..100.
- `null` when the Mac doesn't know: not fetched yet, no such limit on the plan, or an hour of failed fetches (logged out, offline, ...). The board shows an empty bar and no number.
- `pace`: percent of each limit's window (5 hours for `session`, 7 days for the others) left, 0..100. It's what would be left of the limit if usage were spread evenly. `null` when the Mac doesn't know when the limit resets; the board then shows no pace bar.
- With `show_used` in the widget's [settings](#claude), all of these are the other way around: percent used, and percent of the window that has passed. The board shows them in the same way, so it doesn't get to know which ones they are.

## Volume

| `type` | `w` x `h` |
|---|---|
| `rail` | 112x532 |
| `mute` | 112x112 |

| Action | Params | Effect |
|---|---|---|
| `volume.set` | `level`: 0..100 | Set the output volume, and unmute (like the menu bar slider) |
| `volume.mute` | `muted`: bool | Mute or unmute the output |

While the volume rail is dragged, the board sends at most ~10 `volume.set` a second, and the final level on release. If the [layout](#layout) changes during a drag, it ends at the level it had.

### `volume.state`

The Mac's output volume. Sent on every change and at least once a second. The helper polls it every 100ms, so changes made on the Mac (volume keys, menu bar) show up right away.

```json
{"topic": "volume.state", "available": true, "level": 44, "muted": false}
```

- `available`: false when the output device has no volume control (e.g. some HDMI and USB outputs); then the other fields are absent.
- `level`: 0..100. It is kept while muted.

## Macros

| `type` | `id` | `w` x `h` |
|---|---|---|
| `macro` | `mic`, `awake`, `screenshot` or `lock` | 112x112 |

The `id` is the same one as in `macro.run`.

| Action | Params | Effect |
|---|---|---|
| `macro.run` | `id`: `"mic"` or `"awake"`. `on`: bool | Mute or unmute the microphone, or keep the Mac awake or let it sleep again |
| `macro.run` | `id`: `"screenshot"` or `"lock"` | Open the screenshot toolbar (like Cmd-Shift-5), or lock the screen |

### `macro.state`

The macros that have an on and an off. Sent on every change and at least once a second.

```json
{"topic": "macro.state", "mic": false, "awake": true}
```

- `mic`: true while the Mac's microphone (the default input device) is muted. The helper polls it every 100ms, so a change made on the Mac shows up right away.
- `awake`: true while the helper keeps the Mac from sleeping and turning off its screen. It's false again when the helper restarts.
- `null` when the Mac can't turn it on and off: `mic` without a microphone, or with one that can't be muted. The button then does nothing.

## GitHub

| `type` | `w` x `h` |
|---|---|
| `github` | 112x112 |

| Setting | |
|---|---|
| `show_unread`, `show_read` | `false` turns the badge off (see [`github.notifications`](#githubnotifications)) |

| Action | Params | Effect |
|---|---|---|
| `github.open` | | Open the GitHub notifications page in the browser |

### `github.notifications`

What's in the GitHub inbox, for the badges. Each GitHub button gets its own, on every change of what it should show. The helper asks GitHub once a minute (for all of them), so it can be that far behind.

```json
{"topic": "github.notifications", "widget": "github-2", "unread": 2, "read": null}
```

- `widget`: the name of the button.
- `unread`: how many are unread.
- `read`: how many are read, but not done.
- Both are `null` when the Mac doesn't know: not fetched yet, or 10 minutes of failed fetches (logged out, offline, ...). One is also `null` while its badge is turned off in the button's [settings](#github). The board shows no badge then, like for 0.

## Slack

| `type` | `w` x `h` |
|---|---|
| `slack` | 112x112 |

| Setting | |
|---|---|
| `workspace` | The id of the Slack workspace that the button opens: a `T`, then capital letters and digits, e.g. `"T0123ABCD"`. Without it, or if it isn't one, the button just brings Slack to the front. Its badge counts this workspace, or all of them without it (see [`slack.unread`](#slackunread)), and it has the workspace's icon (see [`slack.icon`](#slackicon-blob)) |
| `image` | The name of one of your own images, which takes the place of the icon or of Slack's logo. It's a file in `images/`, next to the layout file, where the Mac app puts them. If it can't be shown, the button looks like it would without it |

| Action | Params | Effect |
|---|---|---|
| `slack.open` | | Open Slack, in the workspace from the button's [settings](#slack) |

### `slack.unread`

How many mentions and direct messages are unread in Slack, for the badge: what Slack shows on its Dock icon. Each Slack button gets its own, on every change of what it should show.

```json
{"topic": "slack.unread", "widget": "slack-2", "count": 2}
```

- `widget`: the name of the button.
- `count`: how many are unread in the workspace from the button's [settings](#slack). Without one, in all workspaces that you're signed in to.
- It's `null` when the Mac doesn't know: Slack isn't running, the button's workspace isn't one that you're signed in to, or the helper can't find the numbers. The board shows no badge then, like for 0.

The numbers are from a file that the Slack app keeps for itself, which isn't documented. The helper looks every second if it changed.

### `slack.icon` (BLOB)

The icon of a Slack button's workspace or your own image for it, which the button shows instead of Slack's logo. Each Slack button gets its own, whenever it should show another one.

```json
{"topic": "slack.icon", "widget": "slack-2", "w": 68, "h": 68, "format": "rgb565a8"}
```

- `widget`: the name of the button.
- Data: `w*h` RGB565 pixels as in `spotify.art`, then `w*h` bytes with the alpha of each (0 is see-through), at the size that Slack has its icons in. They are square: the board rounds the corners.
- It has a small Slack logo in the bottom left corner already, with a see-through gap around it (`host/sidebox_host/artwork.py`).

As a JSON message, without an image, it says that there's none. The button then shows Slack's logo:

```json
{"topic": "slack.icon", "widget": "slack"}
```

That's for a button without an image of your own, and without a workspace in its [settings](#slack), and when the Mac doesn't have the icon: it's still downloading, it couldn't (offline, the icon is gone, ...), or the workspace isn't one that you're signed in to.

The link to the icon is in the same file as the numbers of `slack.unread`. The helper (`host/sidebox_host/slack_icons.py`) only follows links to the two servers that Slack has its icons on, downloads the icon of every workspace once if there's a Slack button, and keeps them until it restarts. The Mac app gets them too (`choices` in [`configurator/README.md`](../configurator/README.md#the-connection-to-the-mac)). If that fails, it tries again every minute.

## Firmware updates

`firmware.*` messages don't go to a widget or a provider. On the board they are handled by `firmware/main/update.c`, and on the Mac by the `sidebox-otg-update` command (`host/sidebox_host/update.py`), which takes the helper's place on the link during an update.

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

**Trial:** new firmware has to prove that it works, because broken firmware could also break updating. It does so when the UI has handled messages from the Mac for 10s in a row, with gaps of at most 3s. `firmware.*` messages don't count, so `sidebox-otg-update` sends `layout` (without its `rotation`), and then `clock` every second, like the helper does. If the board restarts before that, for whatever reason, the previous firmware is back. If there's no proof 60s after boot (it hangs, or never connects), the board restarts by itself.

Firmware on trial doesn't accept an update (`ESP_ERR_OTA_ROLLBACK_INVALID_STATE`), since that would overwrite the firmware to go back to.
