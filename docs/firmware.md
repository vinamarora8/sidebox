# Firmware

Use the Mac app to [set up a new board](../README.md#quick-start), [update it](../README.md#updating) or [reinstall the firmware](troubleshooting.md#reinstalling-the-firmware).

## Hardware

Choose the [Waveshare ESP32-P4-WIFI6-Touch-LCD-4B](https://docs.waveshare.com/ESP32-P4-WIFI6-Touch-LCD-4B) (SKU 31416), the option with the onboard camera interface. Waveshare's store also offers the ESP32-P4-86-Panel-ETH-2RO with Ethernet, RS485 and relays. We haven't tried that board.

**The model name and SKU alone aren't enough.** Waveshare's listing doesn't say which chip revision or display controller you'll get. Ask the seller to confirm both before ordering.

| Part | Sidebox needs | What happens with the other version |
|---|---|---|
| ESP32-P4 chip | v1.x | With v3.x, Sidebox stops before writing anything. |
| Display controller | ST7703 | With JD9365DA, installation can succeed but [the screen stays black](troubleshooting.md#the-screen-stays-black). |

A v1.3 chip can come with either display. You can [check the chip over USB](#esp32-p4-chip-revision). Sidebox doesn't check the display.

### USB ports

Either USB-C port can power the board. macOS needs no extra serial driver.

| Port | USB name | Use |
|---|---|---|
| USB OTG (native USB 2.0 HS) | `sidebox` | Serial link to the Mac helper and firmware updates |
| USB TO UART (CH343P bridge) | `USB Single Serial` | First flash, recovery and logs |

### Board specifications

- ESP32-P4 with 32 MB of PSRAM and an ESP32-C6 co-processor for Wi-Fi 6 and BLE
- 4″ 720×720 IPS display, ST7703 over 2-lane MIPI-DSI
- GT911 capacitive touch, I²C on GPIO7/8
- ES8311 codec, microphone and microSD slot

See the [board support package](https://components.espressif.com/components/waveshare/esp32_p4_wifi6_touch_lcd_4b) and [display driver](../firmware/main/display.c).

### ESP32-P4 chip revision

Sidebox checks the chip during setup. To check it yourself without installing firmware, [install the tools](../README.md#1-install-the-tools), connect **USB TO UART** and run these commands in Terminal. Opening this port restarts the board.

```bash
. ~/esp/esp-idf/export.sh
python -m serial.tools.list_ports -v
```

Look for **USB Single Serial**. Use the `/dev/cu.usbmodem…` path above it in place of the example below. If you're unsure, unplug the board, check which port disappears and plug it back in.

```bash
python -m esptool -p /dev/cu.usbmodem5C930130471 read_mac
```

Look for a line like `Chip is ESP32-P4 (revision v1.3)`. Sidebox supports v1.x.

## Build and update from a checkout

Install the [build tools](../README.md#1-install-the-tools) first. Connect **USB OTG** and run these commands from the root of the repo.

```bash
. ~/esp/esp-idf/export.sh   # once in each new shell
idf.py -C firmware build
uv run --project host sidebox-otg-update
```

The last command sends the image from `firmware/build/`. It takes about 25 seconds to send, restart and check the new firmware. The updater stops the background helper and restores the same one afterwards, even if the update fails.

The Mac app runs the same updater with its own bundled firmware. Sidebox offers an update once per launch if its firmware differs from the board's. With a checkout's helper, use **Update** in Settings. Quitting Sidebox waits for the update to finish. [Sidebox Dev](../configurator/README.md#two-apps) has no firmware.

### Build settings

Change [`firmware/sdkconfig.defaults`](../firmware/sdkconfig.defaults) even for a temporary experiment. The build regenerates `firmware/sdkconfig`, so edits there or through `idf.py menuconfig` won't last.

If the screen freezes even when upright, try a build without `CONFIG_LV_USE_PPA`. This disables the chip's pixel engine for drawing plain images and areas. [Reinstall over UART](#when-to-flash-over-uart) if the board is frozen.

At 90 and 270 degrees, the pixel accelerator can hang in ESP-IDF up to v6.1. See `round_area()` in [display.c](../firmware/main/display.c) for the workaround and “ESP32-P4 PPA Rotation” in the [README of `esp_lvgl_adapter`](https://components.espressif.com/components/espressif/esp_lvgl_adapter) for the patch.

### Other chip revisions

The default build targets v1.x. We haven't tested v3.x on hardware. Changing the chip target doesn't add support for the JD9365DA display.

To experiment with v3.x, remove `CONFIG_ESP32P4_SELECTS_REV_LESS_V3=y` from [`firmware/sdkconfig.defaults`](../firmware/sdkconfig.defaults). ESP-IDF 5.5.6 then targets v3.1 and later. For v3.0, also add `CONFIG_ESP32P4_REV_MIN_300=y`. Run `configurator/mac/build.sh` from the root of the repo to build the app with those settings.

### If an update fails

The board keeps the previous firmware. After a restart, the updater sends the layout and clock for 10 seconds to check that the UI handles messages. If the board crashes during that check, it goes back to the previous firmware immediately. If it hangs or never connects, it goes back after a minute. The updater reports the rollback.

This check can miss bugs that show up later or only with the real helper. You can usually still update over OTG. See the [firmware update protocol](protocol.md#firmware-updates) for how the board decides which image to keep.

## When to flash over UART

Use **USB TO UART** for the first installation, a frozen board or firmware that predates updates over **USB OTG**. You also need it after changing [`firmware/partitions.csv`](../firmware/partitions.csv) or the bootloader configuration.

To use the firmware in the Mac app, [reinstall from the menu bar](troubleshooting.md#reinstalling-the-firmware). To use the firmware in `firmware/build/`, connect **USB TO UART** and run these commands from the root of the repo.

```bash
. ~/esp/esp-idf/export.sh
idf.py -C firmware build
uv run --project host sidebox-uart-flash
```

The command finds the port automatically. Use `--port` if you have more than one device with the same USB chip. Like Sidebox, it checks the chip before writing the firmware and erases the stored rotation. Move the cable back to **USB OTG** when it finishes. The helper sends the rotation again when the board reconnects.

## Read the logs

Connect **USB TO UART** and replace the example port below with the [path for **USB Single Serial**](#esp32-p4-chip-revision). Opening this port resets the board. The helper reconnects automatically if **USB OTG** is also plugged in.

```bash
. ~/esp/esp-idf/export.sh
idf.py -C firmware -p /dev/cu.usbmodem5C930130471 monitor
```

Press `Ctrl+]` to quit the monitor.
