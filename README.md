<div align="center">

<img src="assets/icon.svg" width="96" height="96" alt="">

# sidebox

A desk companion for the Mac.

[Quick start](#quick-start) · [How it's built](#how-its-built) · [Simulator](#simulator) · [Design](design/README.md) · [Protocol](docs/protocol.md) · [Troubleshooting](docs/troubleshooting.md)

<img src="assets/screen.png" width="300" alt="The sidebox screen: volume rail, clock, Claude usage, Spotify player, macro buttons and GitHub notifications">

<sub>The default layout, with sample data. Open [`configurator/index.html`](configurator/index.html) in a browser to move things around, or [`design/index.html`](design/index.html) to try every widget.</sub>

</div>

Built on the Waveshare **ESP32-P4-WIFI6-Touch-LCD-4B** (4" 720x720 touch display). The goal is a macropad with small live displays.

You choose the widgets and where they go in the [Mac app](configurator/README.md). By default, it shows what's playing in Spotify (album art, title, artist and a progress bar), with touch controls for play/pause and skipping tracks. The art is also behind everything, blurred. Above the player are the time and how much of your Claude plan is left. Down the left edge are a volume rail and a mute button for the Mac's output, and along the bottom three macro buttons: mute the microphone, keep the Mac awake and screenshot. The last button shows your GitHub notifications, unread (red) and read but not done (yellow), and opens them in the browser. Each of the two badges can be turned off in the Mac app.

## Quick start

You need a Mac with the Spotify desktop app, the board, a USB-C cable, and [uv](https://docs.astral.sh/uv/) (`brew install uv`).

1. Clone this repo: `git clone https://github.com/vinamarora8/sidebox.git && cd sidebox`
2. Plug the board's **USB TO UART** port into the Mac and flash the firmware. This is a one-time step per board, but it needs ESP-IDF (~10 minutes and ~2GB to install): see [Setup](#setup-macos-one-time) and [Build and flash](#build-and-flash).
3. Plug the **USB OTG** port into the Mac. That's all the board needs day to day: it's powered over this port and talks to the Mac through it. The UART cable is only needed for logs and [a few special cases](#first-time-over-uart).
4. Install the Mac helper, which runs in the background and starts at login:
   ```bash
   host/login-item.sh install
   ```
5. When macOS asks whether the helper may control Spotify, click **Allow**.

Within a few seconds the board switches from "Waiting for the Mac" to what's playing. If it doesn't, check `host/login-item.sh status` and `host/login-item.sh logs`.

## How it's built

The board is a smart display for a helper app running on the Mac. The helper gathers data (Spotify, the clock, ...) and sends it to the board over USB; the board sends back what you tap. See [`docs/protocol.md`](docs/protocol.md).

Each feature has two halves:

- **A widget on the board** (`ui/widgets/<feature>.c`), or a few, written with [LVGL](https://lvgl.io). The UI is plain LVGL with no board-specific code, so it also runs in a desktop simulator.
- **A provider in the helper** (`host/sidebox_host/providers/<feature>.py`) that publishes the feature's topics and handles its actions.

| Directory | What's in it |
|---|---|
| `ui/` | The UI: shell, backdrop, shared theme, and the widgets of each feature |
| `firmware/` | ESP-IDF app: display and USB bring-up, protocol framing, firmware updates |
| `host/` | The Mac helper and the firmware update command (a uv project) |
| `sim/` | Desktop simulator for `ui/` |
| `configurator/` | The Mac app to choose the widgets and move them around, and the page that it shows |
| `docs/` | Protocol spec, troubleshooting |
| `tools/check.sh` | Lint, format, helper, editor, Mac app and simulator tests, firmware build |
| `tools/make-fonts.py` | Converts the design's fonts and its symbols (play, next, ...) for LVGL (run by the builds) |
| `tools/make-images.py` | Converts the design's drawn icons for LVGL (run by the builds) |
| `tools/make-backdrops.py` | Renders the blurred backdrop for a cover, like the helper does (run by the simulator's build) |

## Hardware

- ESP32-P4 (32MB PSRAM in package), ESP32-C6 co-processor for Wi-Fi 6 / BLE
- 4" 720x720 IPS, ST7703 over 2-lane MIPI-DSI
- GT911 capacitive touch (I2C on GPIO7/8)
- ES8311 codec + mic, microSD, 2x USB-C

The board has two USB-C ports, and either one can power it:

- **USB OTG** (native USB 2.0 HS): the link to the Mac helper, and all you need day to day. Shows up as `sidebox`: a serial port, plus a HID device reserved for the macropad.
- **USB TO UART** (a CH343P bridge): logs, and flashing when an update over OTG can't do it. Shows up as `USB Single Serial`.

Docs: [Waveshare wiki](https://docs.waveshare.com/ESP32-P4-WIFI6-Touch-LCD-4B), [BSP](https://components.espressif.com/components/waveshare/esp32_p4_wifi6_touch_lcd_4b).

## Setup (macOS, one time)

```bash
brew install uv node cmake ninja dfu-util ccache sdl2-compat clang-format
mkdir -p ~/esp && cd ~/esp
git clone -b v5.5.6 --recursive --shallow-submodules --depth 1 https://github.com/espressif/esp-idf.git
cd esp-idf && ./install.sh esp32p4
```

This takes ~10 minutes and ~2GB of disk. No serial driver is needed on macOS: the board shows up as `/dev/cu.usbmodem*`.

**Note:** A fresh clone only builds on a Mac. The UI's text font is the Mac's own (San Francisco), which we can't commit, so the first build converts it into `ui/fonts/` (takes a few seconds). That step runs [`tools/make-fonts.py`](tools/make-fonts.py) with `uv` and `node`, and downloads its two dependencies the first time.

## Build and flash

```bash
. ~/esp/esp-idf/export.sh   # in every new shell
idf.py -C firmware build
```

The first build takes a few minutes since it compiles all of ESP-IDF and LVGL. Full builds after that are faster, also in other worktrees, since both builds reuse compiled files through `ccache` (see [`tools/ccache.cmake`](tools/ccache.cmake)).

**Note:** Firmware settings go in `firmware/sdkconfig.defaults`, also to try one out. The build generates `firmware/sdkconfig` from it and replaces it whenever something changed, so changes made there or with `idf.py menuconfig` don't last.

**Note:** Our board has ESP32-P4 chip revision v1.3, so `sdkconfig.defaults` sets `CONFIG_ESP32P4_SELECTS_REV_LESS_V3=y` (ESP-IDF 5.5 targets v3.x by default). For a v3.x board, remove that line and rebuild.

### First time: over UART

A new board needs this once. It puts everything on the board, including the firmware:

```bash
idf.py -C firmware -p /dev/cu.usbmodem5C930130471 flash monitor   # Ctrl+] to quit the monitor
```

Use the **USB TO UART** port here. Its name depends on the board (ours is `/dev/cu.usbmodem5C930130471`): it's the `/dev/cu.usbmodem*` that shows up with only the UART cable plugged in. Opening this port also resets the board.

If the board isn't detected in download mode, hold **BOOT**, tap **RESET**, release **BOOT**, then flash again.

After that, you only need to flash over UART again:

- if the board's firmware is from before updates over OTG
- after a change to `firmware/partitions.csv` or the bootloader's config
- to rescue a board that can't be updated anymore

### After that: over OTG

Once the board has been flashed, new builds go over the **USB OTG** port:

```bash
uv run --project host sidebox-otg-update
```

This sends the last build, so build first. It takes ~25 seconds: ~8 to send the firmware, a restart, and ~10 to check that it works. The command stops the background helper meanwhile, and starts it again at the end.

**If the new firmware doesn't work**, the board goes back to the previous one, and the command says so. "Works" means that it keeps showing what the Mac sends for 10 seconds. If it crashes before that, the previous firmware is back right away; if it hangs or never connects, after a minute. Bugs that only show up later (or only with the real helper, since just the layout and the clock are sent during the check) aren't caught. The board can then usually still be updated.

## The Mac helper

The helper runs in the background, starts at login, and is restarted if it exits:

```bash
host/login-item.sh install    # once (and again if you move the repo)
host/login-item.sh status     # also: restart, stop, start, logs, uninstall
```

It finds the board by its USB name and reconnects if the board reboots or gets unplugged. Until it connects, the board shows "Waiting for the Mac". The first run asks for permission to control Spotify (System Settings > Privacy & Security > Automation). Logs go to `~/Library/Logs/sidebox-host.log`.

To run it in a terminal instead (e.g. while working on it), stop the background one first, since only one helper can talk to the board:

```bash
host/login-item.sh stop
uv run --project host sidebox-host
```

**How it starts at login:** a launchd agent keeps the helper running and restarts it if it exits. The usual home for agents, `~/Library/LaunchAgents`, can be locked on Macs managed by an organization (it is on ours), so the agent lives in `~/Library/Application Support/sidebox/` instead, and a tiny app in Login Items (`~/Applications/sidebox helper.app`) loads it at each login. This works the same on any Mac, with no admin rights needed. Everything points at your checkout of the repo, so rerun `install` if you move it.

**Spotify:** the helper reads Spotify through AppleScript, once a second and right away when Spotify posts a playback notification. Touch controls are run in Spotify directly (not as system media keys, which macOS may send to another app). Prev works like Spotify's own button: it restarts the track unless you're in its first 3 seconds.

**Claude usage:** the helper asks Claude Code for its `/usage` report every 5 minutes, which takes ~2 seconds and doesn't use up any of the plan. It needs Claude Code 2.1.273 or newer, logged in with `/login`. The helper never sees your credentials. The widget shows how much is left of each limit. To see how much you've used instead, turn on "Show usage consumed" in its settings in the Mac app.

**Volume:** the helper checks the Mac's output volume 10 times a second, so the rail follows the volume keys and the menu bar. This needs no permission. Outputs without a volume control (e.g. some HDMI displays) leave the rail and mute doing nothing.

**Macros:** what each button does is in `host/sidebox_host/providers/macro.py`.

- **Microphone:** mutes the Mac's default input device. The button follows changes made on the Mac.
- **Keep awake:** while it's on, the Mac doesn't go to sleep or turn off its screen by itself. Closing the lid still puts it to sleep. It turns off when the helper restarts.
- **Screenshot:** opens the screenshot toolbar, like Cmd-Shift-5.
- **Lock:** locks the screen. It's not in the default layout: to use it, put it in your own (see [the layout file](docs/protocol.md#layout)).

**GitHub:** the helper asks GitHub for your notification counts once a minute, through its command line tool. It needs `gh` (`brew install gh`), logged in with `gh auth login`. The helper never sees your credentials.

**Slack:** the button opens Slack, in the workspace that you choose for it. It isn't in the default layout: drag it onto the screen in the Mac app, then click it to choose one of the workspaces that you're signed in to. There can be a button for each one. The badge is how many mentions and direct messages are unread there. On a button without a workspace it counts all of them, like Slack's icon in the Dock. A button with a workspace shows that one's icon with a small Slack logo on it, or just Slack's logo if the helper can't download it. The white around an icon is cut out, unless the icon would be too dark to see without it. If you'd rather keep it, there's a switch in the button's settings. You can also choose an image of your own there instead. The app keeps a small copy of it in `~/Library/Application Support/sidebox/images`, and never deletes one.

The helper gets the list, the numbers and the links to the icons from a file that the Slack app keeps for itself, so there's no login. That file isn't documented, so an update of Slack can break this: the menu then has no workspaces, or the buttons have no badges or icons, and the helper's log says why. The buttons still open the ones they are set to. A workspace can also be set by hand, with its id as `workspace` in [the layout file](docs/protocol.md#layout). To find the id, open the workspace in the browser: it's the part of the address that starts with a `T` (`app.slack.com/client/T0123ABCD/...`).

**Note:** The board's fonts only cover ASCII for now, so the helper strips accents (`Beyoncé` -> `Beyonce`) and replaces other characters with `?`.

### Choosing the widgets and moving them around

The Sidebox app shows the screen in a window. Drag a widget there, and it moves on the board. On the left are the ones that aren't on the screen: drag them in, or drag others out. Click a widget to see its settings on the right, e.g. which badges the GitHub button shows. Build it once, and then open it from Spotlight:

```bash
configurator/mac/build.sh   # puts it into ~/Applications
```

It needs Apple's developer tools (`xcode-select --install`). See [`configurator/README.md`](configurator/README.md) for what else it does, and for the version to work on the page with.

**If the sidebox stands another way round,** use the two rotate buttons at the top of the app until the picture is upright. Each click turns it by 90 degrees, clockwise or counterclockwise. The sidebox restarts to do that, a second after the last click. If the screen ever freezes while it's turned, see [Troubleshooting](docs/troubleshooting.md#the-screen-freezes-while-its-turned).

**By hand:** where the widgets go is in a file on the Mac, which the app saves to. You can also edit it yourself. If there is none yet, start from a copy of the default layout:

```bash
cp host/sidebox_host/default_layout.json ~/Library/Application\ Support/sidebox/layout.json
```

Then edit the copy. The board follows as soon as you save it.

- `x` and `y` are a widget's top left corner, in board pixels. The screen is 720x720.
- Leave a widget out to hide it.
- `"rotation": 90`, next to `"widgets"`, turns the picture by 90 degrees. 180 and 270 work too.
- Keep `w` and `h` as they are, since every widget has only one size for now.
- If there's a mistake in the file (bad JSON, widgets that overlap or go off the screen), the board keeps the last good layout, and `host/login-item.sh logs` says what's wrong.
- Delete the file to go back to the default.

`sim/layouts/flipped.json` is an example with everything somewhere else. See [`layout`](docs/protocol.md#layout) for the details.

## Simulator

The simulator runs the board's UI in a 720x720 window, fed by a fake helper, so UI work doesn't need a flash cycle:

```bash
cmake -S sim -B sim/build -G Ninja && cmake --build sim/build
sim/build/sidebox-sim --scene paused                       # see `sidebox-sim --help` for scenes
uv run --project host tools/make-backdrops.py cover.png backdrop.png
sim/build/sidebox-sim --art cover.png --backdrop backdrop.png   # any PNG as the album art
sim/build/sidebox-sim --scene long --screenshot out.png    # render one frame to a PNG, no window
sim/build/sidebox-sim --swipe 400,360,180,360 --tap 556,438 --screenshot out.png
# ^ scripted touches before the screenshot; prints each action (e.g. "action: spotify.next")
sim/build/sidebox-sim --touch 556,438,200,60 --screenshot out.png
# ^ hold for 200ms, let go, screenshot 60ms later: catches an animation midway
sim/build/sidebox-sim --time 2026-12-14T09:59:59 --wait 550 --screenshot out.png
# ^ start the clock at this time, let 550ms pass: catches 9:59 turning into 10:00
sim/build/sidebox-sim --drag 80,400,80,267,1000 --screenshot out.png
# ^ drag the volume rail up over 1s (optional: hold still for that many ms, then UP_MS as in --touch)
sim/build/sidebox-sim --layout sim/layouts/flipped.json --tap 416,368 --screenshot out.png
# ^ move the widgets around (any layout file), then tap: play/pause is somewhere else now
```

The first configure downloads LVGL into `~/Library/Caches/sidebox`, which all worktrees share; rebuilds take a couple of seconds. It uses the same LVGL version (read from `firmware/dependencies.lock`) and RGB565 color format as the board, so what you see is what the board shows.

**Note:** `sim/lv_conf.h` mirrors a few settings from `firmware/sdkconfig.defaults` (LVGL's color format and refresh period), so a change to one of those goes in both.

## Build caches

All worktrees share two caches, so a new one doesn't start from scratch. Neither needs regular cleaning:

- **Compiled files** (`ccache`), used by both builds. It deletes old files itself once it reaches its size limit (5GB by default).
- **The simulator's LVGL and cJSON**, in `~/Library/Caches/sidebox/<name>-<version>`. Don't edit these: a change there ends up in every worktree's simulator. Old versions are never deleted (LVGL is ~300MB each), so remove them when you want the space.

If something seems off:

- **The simulator and the board behave differently, or only the simulator's build fails** (e.g. undefined symbols when linking): the shared LVGL may have been edited, or be missing files. The board has its own copy, in `firmware/managed_components/`. `git -C ~/Library/Caches/sidebox/lvgl-v<version> status` should show no changes. If it does, delete `~/Library/Caches/sidebox`: the next configure downloads it again.
- **The build can't find `ccache`:** it was uninstalled after the build folder was made. Delete `sim/build` and `firmware/build`.

To reset both caches, run this while nothing is building. It also clears `ccache` for your other projects:

```bash
rm -rf ~/Library/Caches/sidebox && ccache -C
```

## Development

- Every change goes through a branch and a PR.
- Run `tools/check.sh` before pushing, unless only `.md` files changed (`--fix` applies formatting). It lints the Python and Swift code, tests the helper and the [editor](configurator/README.md), checks C formatting, renders every simulator scene to `sim/build/screens/`, runs the scripted touch tests and builds the firmware. Takes ~1 minute.
- `AGENTS.md` has the architecture rules both humans and coding agents follow (`CLAUDE.md` just imports it).

## Changing the logo

The logo is `assets/icon.svg`. The "waiting" screen shows `assets/logo_240.png`, which is the same logo rendered at 240px and dithered, since the screen's 16-bit color shows rings in the glow otherwise. Replace it with any PNG and rebuild: it is embedded in the firmware as-is and decoded into PSRAM at boot (see `firmware/main/png_image.c`).
