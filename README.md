<img src="assets/icon.svg" width="64" height="64" alt="">

# sidebox

A desk companion for the Mac, built on the Waveshare **ESP32-P4-WIFI6-Touch-LCD-4B** (4" 720x720 touch display). The goal is a macropad with small live displays (volume, Claude usage, time, ...).

Right now it shows what's playing in Spotify (album art, title, artist, album and a progress bar), with touch controls for play/pause and skipping tracks.

## How it's built

The board is a smart display for a helper app running on the Mac. The helper gathers data (Spotify, the clock, ...) and sends it to the board over USB; the board sends back what you tap. See [`docs/protocol.md`](docs/protocol.md).

Each feature has two halves:

- **A view on the board** (`ui/views/<feature>.c`), written with [LVGL](https://lvgl.io). The UI is plain LVGL with no board-specific code, so it also runs in a desktop simulator.
- **A provider in the helper** (`host/sidebox_host/providers/<feature>.py`) that publishes the feature's topics and handles its actions.

| Directory | What's in it |
|---|---|
| `ui/` | The UI: shell, shared theme, one view per feature |
| `firmware/` | ESP-IDF app: display and USB bring-up, protocol framing |
| `host/` | The Mac helper (a uv project) |
| `sim/` | Desktop simulator for `ui/` |
| `docs/` | Protocol spec |
| `tools/check.sh` | Lint, format, simulator tests, firmware build |

## Hardware

- ESP32-P4 (32MB PSRAM in package), ESP32-C6 co-processor for Wi-Fi 6 / BLE
- 4" 720x720 IPS, ST7703 over 2-lane MIPI-DSI
- GT911 capacitive touch (I2C on GPIO7/8)
- ES8311 codec + mic, microSD, 2x USB-C

The board has two USB-C ports, and during development both are plugged into the Mac:

- **USB TO UART** (a CH343P bridge): power, flashing and logs. Shows up as `USB Single Serial`.
- **USB OTG** (native USB 2.0 HS): the link to the Mac helper. Shows up as `sidebox`: a serial port, plus a HID device reserved for the macropad.

Docs: [Waveshare wiki](https://docs.waveshare.com/ESP32-P4-WIFI6-Touch-LCD-4B), [BSP](https://components.espressif.com/components/waveshare/esp32_p4_wifi6_touch_lcd_4b).

## Setup (macOS, one time)

```bash
brew install cmake ninja dfu-util ccache sdl2-compat clang-format
mkdir -p ~/esp && cd ~/esp
git clone -b v5.5.6 --recursive --shallow-submodules --depth 1 https://github.com/espressif/esp-idf.git
cd esp-idf && ./install.sh esp32p4
```

This takes ~10 minutes and ~2GB of disk. No serial driver is needed on macOS: the board shows up as `/dev/cu.usbmodem*`.

## Build and flash

```bash
. ~/esp/esp-idf/export.sh   # in every new shell
idf.py -C firmware build
idf.py -C firmware -p /dev/cu.usbmodem5C930130471 flash monitor   # Ctrl+] to quit the monitor
```

Use the **USB TO UART** port here (`ls /dev/cu.usbmodem*` lists both ports; ours is `/dev/cu.usbmodem5C930130471`). Opening this port also resets the board. The first build takes a few minutes since it compiles all of ESP-IDF and LVGL.

**Note:** Our board has ESP32-P4 chip revision v1.3, so `sdkconfig.defaults` sets `CONFIG_ESP32P4_SELECTS_REV_LESS_V3=y` (ESP-IDF 5.5 targets v3.x by default). For a v3.x board, remove that line, delete `firmware/sdkconfig`, and rebuild.

If the board isn't detected in download mode, hold **BOOT**, tap **RESET**, release **BOOT**, then flash again.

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

**Note:** The usual home for background agents, `~/Library/LaunchAgents`, is locked by IT on this Mac (MDM). So the agent lives in `~/Library/Application Support/sidebox/`, and a tiny app (`~/Applications/sidebox helper.app`, in Login Items) loads it at each login.

**Spotify:** the helper reads Spotify through AppleScript, once a second and right away when Spotify posts a playback notification. Touch controls are run in Spotify directly (not as system media keys, which macOS may send to another app). Prev works like Spotify's own button: it restarts the track unless you're in its first 3 seconds.

**Note:** The board's fonts only cover ASCII for now, so the helper strips accents (`Beyoncé` -> `Beyonce`) and replaces other characters with `?`.

## Simulator

The simulator runs the board's UI in a 720x720 window, fed by a fake helper, so UI work doesn't need a flash cycle:

```bash
cmake -S sim -B sim/build -G Ninja && cmake --build sim/build
sim/build/sidebox-sim --scene paused                       # playing, paused, long, idle, waiting
sim/build/sidebox-sim --art cover.png                      # any PNG as the album art
sim/build/sidebox-sim --scene long --screenshot out.png    # render one frame to a PNG, no window
sim/build/sidebox-sim --swipe 500,216,220,216 --tap 360,624 --screenshot out.png
# ^ scripted touches before the screenshot; prints each action (e.g. "action: spotify.next")
```

The first configure downloads LVGL (~1 minute); rebuilds take a couple of seconds. It uses the same LVGL version (read from `firmware/dependencies.lock`) and RGB565 color format as the board, so what you see is what the board shows.

**Note:** `sim/lv_conf.h` mirrors a few settings from `firmware/sdkconfig.defaults` (fonts, color format, refresh period). A new font goes in both; the simulator fails to compile if you forget.

## Development

- Every change goes through a branch and a PR.
- Run `tools/check.sh` before committing (`--fix` applies formatting). It lints the helper, checks C formatting, renders every simulator scene to `sim/build/screens/`, runs the scripted touch tests and builds the firmware. Takes ~20 seconds.
- `CLAUDE.md` has the architecture rules both humans and Claude follow.

## Changing the logo

The "waiting" screen shows `assets/logo_240.png`. Replace it with any PNG and rebuild: it is embedded in the firmware as-is and decoded into PSRAM at boot (see `firmware/main/png_image.c`).
