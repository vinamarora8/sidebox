<img src="assets/icon.svg" width="64" height="64" alt="">

# sidebox

A desk companion built on the Waveshare **ESP32-P4-WIFI6-Touch-LCD-4B** (4" 720x720 touch display). The goal is a Spotify "now playing" screen that also works as a small macropad for the Mac.

Right now it shows what's playing in Spotify on your Mac (album art, title, artist, album and a progress bar), with touch controls for play/pause and skipping tracks.

## Hardware

- ESP32-P4 (32MB PSRAM in package), ESP32-C6 co-processor for Wi-Fi 6 / BLE
- 4" 720x720 IPS, ST7703 over 2-lane MIPI-DSI
- GT911 capacitive touch (I2C on GPIO7/8)
- ES8311 codec + mic, microSD, 2x USB-C

The board has two USB-C ports, and during development both are plugged into the Mac:

- **USB TO UART** (a CH343P bridge): power, flashing and logs. Shows up as `USB Single Serial`.
- **USB OTG** (native USB 2.0 HS): a composite USB device named `sidebox`: a serial port for the data link with the Mac helper, plus a HID "consumer control" device that can send media keys (unused for now; it's there for the macropad, along with a keyboard later).

Docs: [Waveshare wiki](https://docs.waveshare.com/ESP32-P4-WIFI6-Touch-LCD-4B), [BSP](https://components.espressif.com/components/waveshare/esp32_p4_wifi6_touch_lcd_4b).

## Setup (macOS, one time)

```bash
brew install cmake ninja dfu-util ccache
mkdir -p ~/esp && cd ~/esp
git clone -b v5.5.6 --recursive --shallow-submodules --depth 1 https://github.com/espressif/esp-idf.git
cd esp-idf && ./install.sh esp32p4
```

This takes ~10 minutes and ~2GB of disk. No serial driver is needed on macOS: the board shows up as `/dev/cu.usbmodem*`.

## Build and flash

```bash
. ~/esp/esp-idf/export.sh   # in every new shell
cd firmware
idf.py build
idf.py -p /dev/cu.usbmodem5C930130471 flash monitor   # Ctrl+] to quit the monitor
```

Use the **USB TO UART** port here (`ls /dev/cu.usbmodem*` lists both ports; ours is `/dev/cu.usbmodem5C930130471`). Opening this port also resets the board.

The first build takes a few minutes since it compiles all of ESP-IDF and LVGL.

**Note:** Our board has ESP32-P4 chip revision v1.3, so `sdkconfig.defaults` sets `CONFIG_ESP32P4_SELECTS_REV_LESS_V3=y` (ESP-IDF 5.5 targets v3.x by default). For a v3.x board, remove that line, delete `firmware/sdkconfig`, and rebuild.

If the board isn't detected in download mode, hold **BOOT**, tap **RESET**, release **BOOT**, then flash again.

## Now Playing

With the board plugged in through **both** ports, run the Mac helper:

```bash
uv run host/sidebox_host.py
```

The first run asks for permission to control Spotify (System Settings > Privacy & Security > Automation). The helper finds the board by its USB name, and reconnects if the board reboots or gets unplugged.

How it works:

- The helper reads Spotify's state through AppleScript, once a second and right away whenever Spotify posts a `com.spotify.client.PlaybackStateChanged` notification (play, pause, track change).
- It sends the state as JSON and the album art as raw 360x360 RGB565 pixels over USB serial. See `firmware/main/proto.h` for the wire format.
- The board interpolates the progress bar between updates, and goes back to the idle screen after 5s without a message.

Touch controls:

- Prev / play-pause / next buttons, tap the album art to play/pause, swipe it left/right to skip.
- The board sends each control to the helper as a command (`PROTO_CMD` in `firmware/main/proto.h`), and the helper runs it in Spotify through AppleScript. This targets Spotify directly, unlike system media keys, which macOS may route to another app (e.g. a browser tab). Spotify's new state then comes back to the board right away.
- Prev works like Spotify's own button: it restarts the track, unless you're in its first 3 seconds.

**Note:** The board's fonts only cover ASCII for now, so the helper strips accents (`Beyoncé` -> `Beyonce`) and replaces other characters with `?`.

## UI and simulator

The UI is built with [LVGL](https://lvgl.io) and lives in `ui/ui.c`. It is plain LVGL with no board-specific code, so the same file builds for the board and for a desktop simulator. It has three parts:

- **Model:** LVGL subjects (observable values) such as the title, progress and album art. Data from the Mac only ever updates these.
- **Styles:** reusable `lv_style_t`s, LVGL's equivalent of CSS classes.
- **View:** widgets laid out with flexbox, each bound to the subjects it shows.

The simulator (`sim/`) runs `ui/ui.c` in a 720x720 window with fake track data, so UI changes don't need a flash cycle:

```bash
brew install sdl2-compat   # one time
cmake -S sim -B sim/build -G Ninja && cmake --build sim/build
sim/build/sidebox-sim --scene paused             # scenes: playing, paused, long, idle, waiting
sim/build/sidebox-sim --art cover.png            # use any PNG as the album art
sim/build/sidebox-sim --scene long --screenshot out.png   # render one frame to a PNG, no window
sim/build/sidebox-sim --swipe 500,216,220,216 --tap 360,624 --screenshot out.png
# ^ scripted touches before the screenshot; prints each UI action (e.g. "action: next")
```

The first configure downloads LVGL (~1 minute). Rebuilds take a couple of seconds. The simulator reads the LVGL version from `firmware/dependencies.lock` and uses the same RGB565 color format as the board, so what you see is what the board shows.

**Note:** `sim/lv_conf.h` mirrors a few settings from `firmware/sdkconfig.defaults` (fonts, color format, refresh period). When `ui/ui.c` needs a new font, enable it in both; the simulator fails to compile if you forget.

## Changing the logo

The idle screen shows `assets/logo_240.png`. Replace it with any PNG and rebuild: it is embedded in the firmware as-is and decoded into PSRAM at boot (see `firmware/main/png_image.c`).
