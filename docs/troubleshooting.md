# Troubleshooting

[Build](#building-sidebox) · [Setup](#setting-up-a-new-board) · [Connection](#waiting-for-the-mac) · [Widgets](#a-widget-is-empty) · [Rotation](#the-screen-freezes-while-its-turned) · [Reinstall](#reinstalling-the-firmware)

## Building Sidebox

If a command in the [quick start](../README.md#quick-start) fails, stop there. Check the first error in Terminal. Once you've fixed it, repeat the step that failed. If you already have the `~/sidebox` folder with the source code, skip the download and run just the build.

```bash
cd ~/sidebox && configurator/mac/build.sh
```

### A tool is missing or out of date

- **Apple's tools.** Run `xcode-select --install` if you haven't installed the Command Line Tools. If you upgraded macOS, the tools may still be from the previous version. Check for updates in System Settings → General → Software Update.
- **Homebrew.** If Terminal can't find `brew`, finish the steps at the end of the [Homebrew](https://brew.sh/) installation. If a tool like `uv` is missing, run `brew install uv node cmake ninja dfu-util` again.

To check which macOS SDK the build uses, run this in Terminal. The version should be 26 or newer.

```bash
xcrun --sdk macosx --show-sdk-version
```

### The download stopped

If `git clone` stopped partway through, check your connection. In Finder, press Shift-Command-G and enter `~/esp` for ESP-IDF or `~` for Sidebox. If the failed download left a folder called `esp-idf` or `sidebox`, rename just that incomplete folder. Repeat the `git clone` command and the lines that follow it.

If the ESP-IDF download finished and it was the installation that stopped, run just `~/esp/esp-idf/install.sh esp32p4` again.

### ESP-IDF is missing or the wrong version

> ESP-IDF not found. See “Install the tools” in the README.

The build looks for `idf.py` in your Terminal session first, then for `~/esp/esp-idf/export.sh`. If you don't have ESP-IDF, [install the tools](../README.md#1-install-the-tools).

If you use ESP-IDF for another project, check which version the build will use. If `command -v idf.py` prints a path, run `idf.py --version`. Sidebox needs **v5.5.6**.

To use the copy from the quick start, open a new Terminal window and run these commands. Check the version before building again in that window.

```bash
. ~/esp/esp-idf/export.sh
idf.py --version
```

If another version already lives in `~/esp/esp-idf`, choose a different folder for v5.5.6. Use that path in the `git clone`, `install.sh` and `export.sh` commands. Run the `export.sh` line in each new Terminal window before building.

## Setting up a new board

If you closed **Set up your sidebox**, quit and reopen Sidebox. If you've already used a sidebox on this Mac, [start from the menu bar](#reinstalling-the-firmware).

### The Mac can't find it

1. Check that the cable is in **USB TO UART**. You'll use **USB OTG** after the installation.
2. Try another USB-C data cable. Some cables only charge.
3. If macOS asks to connect an accessory, click **Allow**. If you declined before, unplug the board and plug it in again.
4. Plug the board straight into the Mac.

The board's USB chip appears as **USB Single Serial** in System Information → USB. Other devices use the same USB chip. If you see **More than one USB device found**, unplug the others.

### Its chip isn't supported

If Sidebox says **This sidebox isn’t supported yet**, it found a newer ESP32-P4 and left the software on the board alone. Sidebox needs v1.x. Waveshare sells [the same model](firmware.md#hardware) with v3.x too. You can [build the firmware for v3.x](firmware.md#other-chip-revisions) yourself, but we haven't tried it on a real board.

### The installation stops

- **No answer from the sidebox**. Hold **BOOT**, press and release **RESET**, then release **BOOT**. Both buttons are next to the USB ports. Click **Try again**.
- **The installation was interrupted**. Reconnect the cable to **USB TO UART** and click **Install** (or **Reinstall**).
- **Couldn’t install Sidebox**. Try another data cable and click **Try again**. Click **Copy details** to keep a copy of the error and the installation log.

### It doesn't connect

Check that the cable is in **USB OTG**. Use the same data cable as for the installation. If Sidebox says **Let Sidebox run in the background**, click **Open Login Items** and turn on Sidebox.

If the board says [Waiting for the Mac...](#waiting-for-the-mac), check the helper. If the screen stays black, [the display may be incompatible](#the-screen-stays-black).

### The screen stays black

The screen can go black during installation. If the app says **Connected** and the screen is still black, your board may have a JD9365DA display controller. Even boards with a v1.3 chip can have it. Sidebox checks the chip before installing, but can't tell which display you have. It only drives the ST7703.

Installing Sidebox doesn't damage a board with a JD9365DA. Waveshare publishes [factory firmware](https://github.com/waveshareteam/ESP32-P4-WIFI6-Touch-LCD-4B/tree/main/firmware). We haven't tested restoring it on boards with a JD9365DA or a v3.x chip.

## Waiting for the Mac

Either USB port can power the screen. The helper needs a data cable in **USB OTG**. Open Sidebox and check the status under the window title.

- If it says **Helper stopped (start from settings)**, click the gear, then **Start**.
- If macOS has turned the helper off, allow Sidebox to run in the background in System Settings → General → Login Items.
- If it says **Dev helper**, click the gear, then **Use Sidebox’s helper**.

### Open the helper log

In Finder, press Shift-Command-G, enter `~/Library/Logs` and press Return. Open `sidebox-host.log`. The most recent entries are at the end. Look for `connected to sidebox on` followed by the name of the USB port.

## A widget is empty

If the app says **Connected** and other widgets work, check what the widget needs on the Mac. Open its folder in [widgets](../widgets/) and scroll to **What it needs**. The **Settings** section below it explains each option.

For example, if the player says **No access to Spotify**, allow it to control Spotify in System Settings → Privacy & Security → Automation. [Playback and liking songs](../widgets/player/README.md#what-it-needs) need different permissions.

If the widget still doesn't work, [open the helper log](#open-the-helper-log).

## The screen freezes while it's turned

If the picture freezes with the cable at the top or bottom, turn it back to upright.

1. In Sidebox, click the gear and choose the picture with the cable on the right (0 degrees). This works even while the board is frozen or unplugged. Change it on the Mac first so the helper won't send the old angle again.
2. Unplug the board (both cables if you're using two), then reconnect **USB OTG**. If the board hears from the Mac, it restarts upright.
3. If it freezes before then, [reinstall the firmware](#reinstalling-the-firmware). This erases the angle stored on the board.

If the picture freezes while upright, skip straight to reinstalling.

## Reinstalling the firmware

Use this for a frozen board, one that can't take updates over **USB OTG**, or a second or replacement board. Your widgets and settings stay on the Mac.

1. In the menu bar, choose **Sidebox → Install or Reinstall Firmware…**. You can do this even with the board unplugged.
2. Connect the cable to **USB TO UART**. Click **Reinstall**, even for a new board. This replaces the software on the board and takes about 30 seconds.
3. When Sidebox says **Now move the cable**, move it to **USB OTG**.
4. When you see **Your sidebox is ready**, click **Done**.
