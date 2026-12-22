# Troubleshooting

## Waiting for the Mac

1. Check that the **USB OTG** port is plugged into the Mac with a data cable. Either port can power the screen.
2. Open Sidebox. If it says **Helper stopped**, click the gear and then **Start**. If macOS has turned it off, allow Sidebox to run in the background in System Settings → General → Login Items.
3. If the status says **Dev helper**, the gear shows the checkout it's using. Click **Use Sidebox’s helper** to switch back.
4. Run `host/login-item.sh status` and `host/login-item.sh logs` from the repo. The log is also in `~/Library/Logs/sidebox-host.log`. Check that there isn't another helper running in a terminal.

## The screen freezes while it's turned

At 90 and 270 degrees, a bug in ESP-IDF (up to v6.1) can freeze the picture. The firmware works around it (see `round_area()` in [`firmware/main/display.c`](../firmware/main/display.c)), so this shouldn't happen. If it does, turn the picture back to upright:

1. Open the settings in the Sidebox app (the gear at the top) and choose the rotation with the cable on the right, which is 0 degrees. This also works while the board is frozen or unplugged. Do this first: the angle is saved on the Mac too, and the helper would send it to the board again.
2. Unplug the board (both ports, if both are in use) and plug it into the **USB OTG** port again. If it runs for long enough to hear from the Mac, it restarts upright, and you're done.
3. If it freezes again before that, erase the angle that's stored on the board. Plug in the **USB TO UART** port too, and run this with the [ESP-IDF tools](../README.md#1-install-the-tools) installed:
   ```bash
   . ~/esp/esp-idf/export.sh
   parttool.py -p /dev/cu.usbmodem5C930130471 erase_partition --partition-name=nvs
   ```
   The port's name depends on the board: see [how to find the UART port](../README.md#3-flash-the-board-once).

**Note:** Flashing the firmware again doesn't help, over either port: it leaves the stored angle as it is. Erasing `nvs` is safe, since the angle is all that the board stores there.

If the picture freezes while it's upright, it's something else, and the steps above don't help. The chip's pixel engine also draws plain images and areas (`CONFIG_LV_USE_PPA` in [`firmware/sdkconfig.defaults`](../firmware/sdkconfig.defaults)), so try a build without that. A frozen board doesn't take updates, so [flash it over the UART port](../README.md#3-flash-the-board-once).

180 degrees isn't affected by the bug. If the board has to stand at 90 or 270 degrees and keeps freezing, ESP-IDF itself can be patched: see "ESP32-P4 PPA Rotation" in the [README of `esp_lvgl_adapter`](https://components.espressif.com/components/espressif/esp_lvgl_adapter).
