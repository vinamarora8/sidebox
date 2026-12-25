# Firmware

For a new board, follow the [quick start](../README.md#quick-start). For everyday [updates](../README.md#updating), use Sidebox with the cable in **USB OTG**.

## Build and update from a checkout

Install the [build tools](../README.md#1-install-the-tools) first. Connect **USB OTG** and run these commands from the root of the repo.

```bash
. ~/esp/esp-idf/export.sh   # once in each new shell
idf.py -C firmware build
uv run --project host sidebox-otg-update
```

The last command sends the image from `firmware/build/`. It takes about 25 seconds to send, restart and check the new firmware. The updater stops the background helper and restores the same one afterwards, even if the update fails.

The Mac app runs the same updater with its own bundled firmware. Sidebox offers an update once per launch or connection if its firmware differs from the board's. With a checkout's helper, use **Update** in Settings. Quitting Sidebox waits for the update to finish. [Sidebox Dev](../configurator/README.md#two-apps) has no firmware.

### Build settings

Change [`firmware/sdkconfig.defaults`](../firmware/sdkconfig.defaults) even for a temporary experiment. The build regenerates `firmware/sdkconfig`, so edits there or through `idf.py menuconfig` won't last.

If the screen freezes even when upright, try a build without `CONFIG_LV_USE_PPA`. This disables the chip's pixel engine for drawing plain images and areas. [Reinstall over UART](#when-to-flash-over-uart) if the board is frozen.

### ESP32-P4 chip revision

Sidebox defaults to the ESP32-P4 revision in our board, v1.3. To check yours before building, connect **USB TO UART** and find the serial port.

```bash
. ~/esp/esp-idf/export.sh
python -m serial.tools.list_ports -v
```

Look for **USB Single Serial**. Use the `/dev/cu.usbmodem…` path above it in place of the example below. If you're unsure, unplug the board, check which port disappears and plug it back in.

```bash
python -m esptool -p /dev/cu.usbmodem5C930130471 read_mac
```

Look for a line like `Chip is ESP32-P4 (revision v1.3)`. Use the chip revision shown there to choose the settings in [`firmware/sdkconfig.defaults`](../firmware/sdkconfig.defaults).

- For **v1.x**, keep the defaults.
- For **v3.x** (untested on hardware), remove `CONFIG_ESP32P4_SELECTS_REV_LESS_V3=y`. ESP-IDF 5.5.6 then targets v3.1 and later. If you have **v3.0**, also add `CONFIG_ESP32P4_REV_MIN_300=y`.

After changing the settings, [build Sidebox](../README.md#2-build-the-mac-app-and-firmware) from your existing checkout with `configurator/mac/build.sh`. If a future `git pull` stops because it would overwrite your edits to `sdkconfig.defaults`, undo just the revision change, pull again and reapply it before building.

### If an update fails

The board keeps the previous firmware. After a restart, the updater sends the layout and clock for 10 seconds to check that the UI handles messages. If the board crashes during that check, it goes back to the previous firmware immediately. If it hangs or never connects, it goes back after a minute. The updater reports the rollback.

This check can miss bugs that show up later or only with the real helper. You can usually still update over OTG. See the [firmware update protocol](protocol.md#firmware-updates) for how the board decides which image to keep.

## When to flash over UART

In the Mac's menu bar, choose **Sidebox → Install or Reinstall Firmware…** if any of these apply.

- The board froze or no longer accepts updates over **USB OTG**.
- You're setting up a second or replacement board on this Mac.
- The firmware on the board predates updates over **USB OTG**.

You can do this even if the board is disconnected or doesn't respond. The menu item is grayed out only while an update or installation is running or another sheet is open.

1. Connect the board to your Mac using **USB TO UART**.
2. Click **Reinstall**, even for a second board. Sidebox copies the firmware that comes with the app to the board. This takes about 30 seconds.
3. When Sidebox says **Now move the cable**, move it to **USB OTG**.

Your widgets and settings stay on the Mac. Reinstalling erases the rotation stored on the board. The helper sends it again when the board reconnects.

If you've changed [`firmware/partitions.csv`](../firmware/partitions.csv) or the bootloader configuration, [rebuild Sidebox](../README.md#2-build-the-mac-app-and-firmware) and reinstall as above.

You can also flash directly from a checkout. Connect **USB TO UART** and run this after a [firmware build](#build-and-update-from-a-checkout).

```bash
uv run --project host sidebox-uart-flash
```

The command finds the port automatically. Use `--port` if you have more than one device with the same USB chip. Like Sidebox, it checks the chip before writing the firmware and erases the stored rotation.

`idf.py flash` works too, but leaves the rotation as it is.

To read the logs, connect **USB TO UART** and replace the example port below with the [path for **USB Single Serial**](#esp32-p4-chip-revision). Opening this port resets the board. The helper reconnects automatically if **USB OTG** is also plugged in.

```bash
. ~/esp/esp-idf/export.sh
idf.py -C firmware -p /dev/cu.usbmodem5C930130471 monitor
```

Press `Ctrl+]` to quit the monitor. To start it right after a UART flash, use `flash monitor` in place of `flash`.

## Hardware

The [Waveshare ESP32-P4-WIFI6-Touch-LCD-4B](https://docs.waveshare.com/ESP32-P4-WIFI6-Touch-LCD-4B) has two USB-C ports. Either can power it. macOS needs no extra serial driver.

| Port | USB name | Use |
|---|---|---|
| USB OTG (native USB 2.0 HS) | `sidebox` | Serial link to the Mac helper and firmware updates |
| USB TO UART (CH343P bridge) | `USB Single Serial` | First flash, recovery and logs |

- ESP32-P4 with 32 MB of PSRAM and an ESP32-C6 co-processor for Wi-Fi 6 and BLE
- 4″ 720×720 IPS display, ST7703 over 2-lane MIPI-DSI
- GT911 capacitive touch, I²C on GPIO7/8
- ES8311 codec, microphone and microSD slot

See the [board support package](https://components.espressif.com/components/waveshare/esp32_p4_wifi6_touch_lcd_4b) and [display driver](../firmware/main/display.c).
