# Troubleshooting

## Setting up a new board

### The Mac can't find it

1. Check that the cable is in the port marked **USB TO UART**. The other one, **USB OTG**, is for after the installation.
2. Try another cable: some only charge.
3. If macOS asks whether to connect an accessory, click **Allow**. If you've said no before, unplug the board and plug it in again.
4. Plug it straight into the Mac, not into a hub.

Sidebox looks for the USB chip on the board (**USB Single Serial** in System Information → USB). If you have more than one device with that chip, unplug the others.

### Its chip isn't supported

Waveshare sells this board with two versions of the ESP32-P4, v1.x and v3.x. Sidebox only runs on v1.x for now, and checks that before it writes anything. You can [build the firmware for v3.x](firmware.md#esp32-p4-chip-revision) yourself, but we haven't tried it on a real board.

### It doesn't connect

1. Check that the cable is in **USB OTG**, and that it isn't only for charging. If you used another cable for the installation, use that one.
2. If the board says **Waiting for the Mac**, its firmware works: see [below](#waiting-for-the-mac).

### The screen stays black

There are two versions of this display, and Sidebox only works with the one that has an ST7703 controller. If the status says **Connected** and the screen is black, yours may have the other one (JD9365DA). It isn't supported yet.

## Waiting for the Mac

1. Check that the **USB OTG** port is plugged into the Mac with a data cable. Either port can power the screen.
2. Open Sidebox. If it says **Helper stopped**, click the gear and then **Start**. If macOS has turned it off, allow Sidebox to run in the background in System Settings → General → Login Items.
3. If the status says **Dev helper**, the gear shows the checkout it's using. Click **Use Sidebox’s helper** to switch back.
4. Check the helper's log. In Finder, choose **Go → Go to Folder…**, enter `~/Library/Logs` and open `sidebox-host.log`.

If you're [working from a checkout](development.md#mac-helper), check that you don't have another helper running in a terminal.

## The screen freezes while it's turned

At 90 and 270 degrees, a bug in ESP-IDF (up to v6.1) can freeze the picture. The firmware works around it (see `round_area()` in [`firmware/main/display.c`](../firmware/main/display.c)), so this shouldn't happen. If it does, turn the picture back to upright:

1. Open the settings in the Sidebox app (the gear at the top) and choose the rotation with the cable on the right, which is 0 degrees. This also works while the board is frozen or unplugged. Do this first: the angle is saved on the Mac too, and the helper would send it to the board again.
2. Unplug the board (both ports, if both are in use) and plug it into the **USB OTG** port again. If it runs for long enough to hear from the Mac, it restarts upright, and you're done.
3. If it freezes again before that, move the cable to **USB TO UART**. In the Mac's menu bar, choose **Sidebox → Install or Reinstall Firmware…** just below **Settings…**. Click **Reinstall**. When Sidebox asks, move the cable back to **USB OTG**.

> [!NOTE]
> A frozen board can't take updates over **USB OTG**. Reinstalling over **USB TO UART** erases the angle stored on the board. Your widgets and settings stay on the Mac.

If the picture freezes while it's upright, changing the angle won't help. You can still [reinstall the firmware from the menu bar](firmware.md#when-to-flash-over-uart).

180 degrees isn't affected by the bug. If the board has to stand at 90 or 270 degrees and keeps freezing, ESP-IDF itself can be patched: see "ESP32-P4 PPA Rotation" in the [README of `esp_lvgl_adapter`](https://components.espressif.com/components/espressif/esp_lvgl_adapter).
