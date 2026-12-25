# Board ↔ Mac protocol

The board and the Mac helper talk over the board's **USB OTG** port, which shows up on the Mac as a serial port named `sidebox`. This doc has what all features share: [framing](#framing), the [layout](#layout), the [backdrop](#backdrop), the [heartbeat](#heartbeat) and [firmware updates](#firmware-updates).

Each feature has a README in its folder in [`widgets/`](../widgets/README.md), with the rest: its widgets, their settings, its actions (board → Mac) and its topics (Mac → board). For a new one, copy any of them. Nothing in here has to change.

Together they are the single source of truth: change them in the same PR as the code on both sides.

## Framing

Every message is a frame:

```
frame := 0xA5 0x5A  type:u8  len:u32le  payload[len]
```

| `type` | Payload | Direction |
|---|---|---|
| `0x01` JSON | A UTF-8 JSON object (max 32 KiB, which is enough for up to ~250 widgets in a [layout](#layout)) | both |
| `0x02` BLOB | `hdr_len:u32le`, a JSON header (`hdr_len` bytes), then binary data (max 1 MiB in all) | Mac → board |

- **Mac → board** messages carry a `"topic"`: `{"topic": "spotify.state", ...}`. A BLOB's header carries the topic, the binary data is e.g. pixels.
- **Board → Mac** messages carry an `"action"`: `{"action": "spotify.next"}`, plus any parameters.
- Both can have a `"widget"`: the `name` that one widget has in the [layout](#layout). A BLOB has it in its header.
  - In a topic, it's the only widget that gets it. Without it every widget of the feature does. If there's none with that name, the topic is dropped: the widget may just have left the screen.
  - In an action, it's the widget that was touched. The board adds it to every action of a widget that has a name, and the helper gives every widget one. So each action has it, besides the params in its feature's README:

    ```json
    {"action": "macro.run", "id": "lock", "widget": "lock-2"}
    ```
- Topics and actions are namespaced by feature (`spotify.*`). Each feature's topics are handled by its widgets on the board (`widgets/<feature>/widget.c`) and its actions by one helper provider (`provider.py`, next to it). There are three exceptions: [`layout`](#layout) and [`backdrop.*`](#backdrop) are for the UI as a whole, so `ui/` handles them on the board and the main loop (`app.py`) on the Mac, and `firmware.*` is about the board itself (see [Firmware updates](#firmware-updates)).
- When the helper (re)connects it resends every topic's current value, so the board never has to ask. It does the same for one feature when a widget of it is added to the [layout](#layout).

Implementations: `firmware/main/link.c` (board), `host/sidebox_host/protocol.py` (Mac).

## `layout`

Where the widgets go, how the screen is turned, and if it shows the FPS counter. It's the first thing the helper sends when it connects, and it's sent again whenever it changes. The board shows "Waiting for the Mac" until it has one, and forgets it when it restarts (except for `rotation`, see below).

```json
{"topic": "layout", "rotation": 0, "show_fps": false, "widgets": [
  {"type": "rail", "name": "rail", "x": 24, "y": 24, "w": 112, "h": 532},
  {"type": "clock", "name": "clock", "x": 164, "y": 24, "w": 252, "h": 182},
  {"type": "macro", "id": "mic", "name": "macro-mic", "x": 164, "y": 584, "w": 112, "h": 112},
  {"type": "macro", "id": "mic", "name": "mic-2", "x": 24, "y": 24, "w": 112, "h": 112, "page": 1}
]}
```

- `rotation`: how far the picture is turned, in degrees: 0, 90, 180 or 270. Clockwise, and 0 is how the panel is built in. Positions don't depend on it.
- `show_fps`: whether there's an FPS counter in the top right corner, over the widgets. It's off when the board starts, and without the field it stays as it is. In the file it can be left out, which is the same as `false`.
- `type`: which widget. Each feature's README has its types, with their sizes. Only some have an `id`.
- `name`: tells several of the same `type` and `id` apart. Any text, and no two widgets have the same one. The helper always sends it. The board takes a missing one as `""`, which is another name than the one that the helper would send.
- `x`, `y`: its top left corner, in board pixels. The screen is 720x720.
- `w`, `h`: its size, in board pixels.
- `page`: which page it's on, from 0 to 9. Without it, it's on the first one (0). `x` and `y` are the place on that page.

What the board does with it:

- It builds a widget when it enters the layout, and deletes it when it leaves. Entries in two layouts are the same widget if `type`, `id` and `name` match, and that one is only moved. A new one has nothing to show until it gets its topics.
- Several of the same `type` and `id` work independently. Each gets every topic of its feature, except for the ones that are for another widget (see [Framing](#framing)).
- **Pages:** there are as many as the highest `page` says, also if there's nothing on one in between. With more than one, swiping sideways goes to the next or previous one, and dots at the bottom show which one it is. That's all up to the board: it doesn't tell the Mac which page is on the screen. The widgets on the other pages stay built and get their topics as usual. A new layout leaves the page as it is, unless it's gone: then the last one shows. After a restart it's the first one.
- **Sizes:** every widget has only one size for now, the one in its feature's README. If `w` and `h` say something else, the board logs a warning and shows the widget in its own size anyway, with its top left corner at (`x`, `y`). It may then cover a neighbor, or leave a gap.
- A `type` or `id` that it doesn't know is skipped with a warning, since the Mac may be newer than the firmware. Unknown fields are ignored.
- If a finger is down when the layout changes, that touch is dropped: nothing is tapped, and nothing else happens until the finger lifts. If a widget has a [panel](../widgets/README.md#opening-a-panel) open, it closes. Getting the same layout again changes nothing.
- It doesn't look for overlaps. That's up to the Mac.
- **Rotation:** the display's driver can only turn the picture from the start, so for a new `rotation` the board restarts. It waits until there was no other one for 1s, so a few in a row are one restart. Without the field, or with any other number, the rotation stays as it is. `sidebox-otg-update` leaves it out, since a restart would get in the way of the update.

> [!IMPORTANT]
> The rotation is an exception: it's the only thing that the board stores. It has to know it when it starts, which is before it hears from the Mac. Everything else comes from the Mac every time, and should stay that way.

**Note:** LVGL's log is off in the firmware, so only the simulator prints these warnings.

**The layout file:** the helper takes the layout from `~/Library/Application Support/sidebox/layout.json`, which is this message without its `topic`, plus the widgets' settings and an optional `background` object. The Mac app in `configurator/` saves to it too. `host/sidebox_host/layout_file.py` has the rules for it. The helper checks the file 10 times a second, so the board follows right after a save.

- Without a file it sends the default layout, `host/sidebox_host/default_layout.json`.
- A file with a mistake is ignored, and the helper's log says why. The board keeps the last good layout, or gets the default one if there hasn't been any since the helper started. Mistakes are: bad JSON, a widget without a `type` or without whole numbers for `x`, `y`, `w` and `h`, one that isn't completely on the screen, two on the same page that overlap, a `page` other than 0 to 9, a `rotation` other than 0, 90, 180 or 270 (without one it's 0), a `show_fps` other than `true` or `false`, two with the same `name`, and more than fits in a message (32 KiB, with all the names in it).
- When a widget is added that wasn't in the layout before, the helper resends the current value of all topics of its feature, right after the `layout`. Some are otherwise only sent on a change, so a new widget could stay empty for a long time. A widget that only moves, or gets other settings, isn't a new one. One with another `name` is, like for the board.
- The helper doesn't know which widgets and sizes the board has, so it passes on everything else about a widget as it is, except for its `settings`. Other fields can only be text, whole numbers, booleans or `null`.

**Background.** The Mac keeps `background` out of the layout message. With `"artwork": true` (the default), the backdrop shows blurred artwork when a player is on the screen and a cover is available. With `false`, the player still shows the cover. When the artwork is off or unavailable, `color` sets the screen color as `"#rrggbb"` (default `"#07080b"`). An invalid background setting makes the layout file invalid.

**Names:** a widget only needs a `name` in the file if there are several of its kind. Without one (or with `""`), it's named after its kind: its `type`, plus `-` and its `id` if it has one (`clock`, `macro-mic`). These count too, so nothing else can be named `clock` while there's a clock without a name. The helper fills them in for the board and the providers, but never writes them into the file. The Mac app only writes one for a widget that you add there, if its kind's name is taken. So this is a file with two GitHub buttons:

```json
{"widgets": [
  {"type": "github", "x": 444, "y": 584, "w": 112, "h": 112},
  {"type": "github", "name": "github-2", "x": 584, "y": 584, "w": 112, "h": 112}
]}
```

**Settings:** a widget can also have `settings`, an object with anything in it:

```json
{"type": "github", "x": 584, "y": 584, "w": 112, "h": 112, "settings": {"top_color": "blue"}}
```

They stay on the Mac. The helper gives them to the provider that the widget belongs to (`on_settings()` in `host/sidebox_host/providers/base.py`), and the provider then sends the board what to show. If two widgets of a kind can have to show something else, each gets its own topic, with its name in `widget`. Each feature's README has the settings of its widgets.

## Backdrop

What's behind the widgets: a full-screen image, or a solid color. The helper decides which, and the board shows what it gets last. Both topics are for no widget, so they never have a `widget`.

| Topic | Fields | What the board does |
|---|---|---|
| `backdrop.color` | `color`: `"#rrggbb"` | Drops the image, and fills the screen with the nearest color that its 16-bit panel has |
| `backdrop.image` (BLOB) | `w`, `h`: 720, `format`: `"rgb565"` | Shows the pixels as they are: `w*h` RGB565, little-endian (1,036,800 bytes, which just fits in the 1 MiB a BLOB may have) |

```json
{"topic": "backdrop.color", "color": "#07080b"}
```

```json
{"topic": "backdrop.image", "w": 720, "h": 720, "format": "rgb565"}
```

- The board starts out with `#07080b` (`THEME_SCREEN` in `ui/theme.h`), and the waiting screen hides it until there is a layout. A color that isn't `#` and six hex digits is ignored with a warning.
- The helper sends one of them when it connects, and again whenever its choice changes. It's always one of these:
  - **Artwork:** if `background.artwork` is on and a provider offers some (`artwork` in `host/sidebox_host/providers/base.py`) while one of its widgets is in the layout, it's blurred and darkened (`host/sidebox_host/backdrop.py`), then sent as `backdrop.image`. Like `.backdrop` in `design/theme.css`, and dithered so the gradients stay smooth in 16-bit color. If several do, the first provider's wins. Right now only `spotify` offers any: the cover of what's loaded, also while paused.
  - **Otherwise,** `backdrop.color` with `background.color`. It defaults to `#07080b`, the color of `.screen` in `design/theme.css`. So the art goes away as soon as the last widget that offered it leaves the layout, or its provider has none, and it comes back when one is added again.
- The helper skips rendering and sending full-screen art while the switch is off or no provider with art has a widget in the layout.

## Heartbeat

The board shows "Waiting for the Mac" after 5s without any message. The helper sends [`clock`](../widgets/clock/README.md#topics) every second, which doubles as the heartbeat.

## Firmware updates

`firmware.*` messages don't go to a widget or a provider. On the board they are handled by `firmware/main/update.c`, and on the Mac by the helper's main loop. During an update, `host/sidebox_host/update.py` takes the helper's place on the link. Sidebox and `sidebox-otg-update` both run it.

The flash has two app slots. An update is written into the one that isn't running, and then the board restarts into it.

| Mac → board | Fields | Board's reply |
|---|---|---|
| `firmware.status` | | `firmware.status` |
| `firmware.chunk` (BLOB) | `offset`: where this chunk goes in the image. `size`: of the whole image, in bytes | `firmware.progress` or `firmware.error` |

| Board → Mac | Params |
|---|---|
| `firmware.status` | `hash`: the running firmware's `app_elf_sha256` (64 lowercase hex digits). `slot`: the one it runs from, `"ota_0"` or `"ota_1"`. `trial`: true until new firmware has proven that it works (see below) |
| `firmware.progress` | `received`: bytes written so far |
| `firmware.error` | `message`: an ESP-IDF error name, e.g. `"ESP_ERR_OTA_VALIDATE_FAILED"` |

The helper asks for `firmware.status` when it connects. Sidebox offers an update if the hash differs from the one in its image, or if the board answers with just a `version` instead of a hash (older firmware). Firmware from before OTG updates doesn't answer, so there's no offer.

- Chunks go in order, one at a time: the Mac waits for the reply before it sends the next. It sends 64 KiB per chunk, which is what the flash erases fastest.
- A chunk at offset 0 starts a new update, also when the last one was never finished.
- The reply to the last chunk comes once the board has checked the whole image (it contains its own hash). The board then restarts into it ~300ms later.
- After an error the board keeps running its current firmware, and the Mac starts over from offset 0.

**Trial:** new firmware has to prove that it works, because broken firmware could also break updating. It does so when the UI has handled messages from the Mac for 10s in a row, with gaps of at most 3s. `firmware.*` messages don't count, so `sidebox-otg-update` sends `layout` (without its `rotation`), and then `clock` every second, like the helper does. If the board restarts before that, for whatever reason, the previous firmware is back. If there's no proof 60s after boot (it hangs, or never connects), the board restarts by itself.

Firmware on trial doesn't accept an update (`ESP_ERR_OTA_ROLLBACK_INVALID_STATE`), since that would overwrite the firmware to go back to.
