# sidebox: notes for agents

A desk companion for the user's Mac on a Waveshare ESP32-P4 4" 720x720 touch display. Today it shows Spotify's now playing with touch controls. It's growing into a macropad plus small displays (volume slider, Claude plan usage, date/time, ...), possibly as several swipeable views or one dashboard. Features are designed as we go, so expect requests the current structure didn't anticipate.

## Architecture

```
ui/               All UI. Plain LVGL, no platform code: builds for the board and sim/.
  ui.c              Shell: hosts views, routes messages, "waiting for the Mac" screen
  theme.c/.h        Shared colors, fonts, text styles, layout helpers
  view.h            The view interface (create, on_message, on_blob, ui_send_action)
  views/<feature>.c One self-contained view per feature (its model, styles, widgets)
firmware/main/    Board glue only: display + USB bring-up, protocol framing (link.c)
host/             Mac helper (uv project). Always running, as a login item (login-item.sh)
  sidebox_host/providers/<feature>.py  One provider per feature: topics out, actions in
sim/              Desktop simulator for ui/, with a fake helper and scripted touches
design/           The screen as a working web page. Source of truth for look, layout and motion
docs/protocol.md  Framing + every topic and action. The single source of truth.
tools/check.sh    Lint, format, simulator tests, firmware build
```

**A feature is:** `ui/views/<feature>.c` + `host/sidebox_host/providers/<feature>.py` + its topics/actions in `docs/protocol.md`, registered in `views/views.h` + `ui.c` and `providers/__init__.py`. Data flows Mac → board as topics (`spotify.state`), user input flows board → Mac as actions (`spotify.next`). The board never talks to macOS or the internet itself.

## Rules

- **Flag architecture mismatches before writing code.** If a request doesn't fit this structure (it needs special cases in shared code, views reaching into each other, protocol hacks, platform code in `ui/`, ...), stop and tell the user first:
  1. What doesn't fit, and why.
  2. The options, e.g. a shim vs. rearchitecting, each with a rough effort estimate (files touched, hours/sessions) and what the shim costs long-term.
  3. Your recommendation.
  Never silently shim. If the user picks a shim, mark it with a `// SHIM:` / `# SHIM:` comment saying why, so it's easy to find and undo later.
- **`design/` is the source of truth for how the UI looks and moves.** A UI change starts there, in the same PR as the `ui/` change. Copy its numbers (board pixels, colors, durations) instead of eyeballing them. If the board can't do what it says, change the design with the user's OK; never let `ui/` and `design/` drift. See `design/README.md`.
- `ui/` stays platform-free: no ESP-IDF, FreeRTOS or SDL includes. Anything platform-specific goes through `ui_platform_t`.
- Views and providers don't know about each other; they only talk through topics and actions.
- A protocol change updates `docs/protocol.md`, the view and the provider in the same PR.
- Shared look goes in `theme.c`; reuse it before adding styles. View-specific styles stay in the view.
- `sim/lv_conf.h` mirrors `firmware/sdkconfig.defaults` for fonts, color format and refresh period. A new font goes in both.
- No dead code, commented-out code or speculative abstractions. Delete instead.
- Code should read well: short functions, comments that say *why*, names over comments.

## Workflow

- One branch + PR per feature or fix (`feat/...`, `fix/...`, `refactor/...`). Never commit to `main` directly. Conventional commit titles (`feat:`, `fix:`, `refactor:`, `chore:`, `docs:`); PR descriptions follow the user's GitHub writing style.
- Run `tools/check.sh` before every commit; it must pass (`--fix` applies formatting). Add touch tests there for new interactive UI.
- The helper runs in the background (`host/login-item.sh`). After changing helper code, `host/login-item.sh restart`. To run it in a terminal instead, `stop` it first: only one helper may talk to the board.
- UI changes: check them in the simulator first (`--screenshot`, then look at the PNG) against `design/index.html`. Agents can't see the board, so ask the user to confirm on-device behavior before calling it done.
- Hardware facts to rely on: ~59Hz panel, ~14ms to redraw a 240px image; RAM/PSRAM usage is logged by `perf.c` 15s after boot.

## Commands

```bash
tools/check.sh                                      # before every commit
. ~/esp/esp-idf/export.sh                           # once per shell, for idf.py
idf.py -C firmware build
idf.py -C firmware -p /dev/cu.usbmodem5C930130471 flash
host/login-item.sh restart | stop | start | status | logs   # the background helper
uv run --project host sidebox-host                  # the helper in a terminal (stop the other first)
sim/build/sidebox-sim --scene paused                # simulator window
open design/index.html                              # the design, in a browser
sim/build/sidebox-sim --tap 360,624 --screenshot out.png   # scripted touch + screenshot
```

## Board quirks

- Two USB-C ports, either can power the board. **OTG** (`/dev/cu.usbmodem1234561`, "sidebox"): the helper's link, plus a HID device reserved for the macropad; all that's needed day to day. **UART** (`/dev/cu.usbmodem5C930130471` on this board, "USB Single Serial"): flashing and logs.
- Opening the UART port (e.g. to read logs) resets the board. The helper reconnects on its own.
- ESP32-P4 chip revision v1.3, so `CONFIG_ESP32P4_SELECTS_REV_LESS_V3=y`.
- Fonts are ASCII-only: the helper folds text with `board_text()`.
- LVGL isn't thread-safe. On the board, `ui_*` calls need `bsp_display_lock()` (link.c does it); LVGL callbacks already run with it held.
