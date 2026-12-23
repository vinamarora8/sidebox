<h1>
<img src="assets/icon.svg" width="128" height="128" align="left" alt="">
sidebox
</h1>

A touchscreen macropad and live dashboard for your Mac.

[Quick start](#quick-start) · [Using Sidebox](#using-sidebox) · [Updating](#updating) · [Troubleshooting](docs/troubleshooting.md) · [Development](docs/development.md)

<img src="assets/hero.jpg" width="100%" alt="The sidebox on a desk, next to a keyboard">

See what's playing, adjust the volume or mute your mic without switching windows. Choose the widgets in the Mac app and drag them where you want them on the 4″ screen.

## Quick start

You'll need a Mac running **macOS 26 or newer**, a [Waveshare ESP32-P4-WIFI6-Touch-LCD-4B](https://docs.waveshare.com/ESP32-P4-WIFI6-Touch-LCD-4B) ([Amazon](https://www.amazon.com/dp/B0FBRHYH2G)) and one **USB-C data cable**. You'll use the board's **USB TO UART** port for the first flash, then move the cable to **USB OTG** for everyday use.

### 1. Install the tools

For the first flash, you'll need to build the firmware from source on your Mac. Once the board runs Sidebox, the Mac app can [update it](#updating) for you.

If you don't have Apple's Command Line Tools, run `xcode-select --install` in Terminal and finish the installation. You'll also need [Homebrew](https://brew.sh/).

Run these commands once on your Mac. ESP-IDF, the toolkit for the board, takes about 10 minutes and 2 GB to install.

```bash
brew install uv node cmake ninja dfu-util
mkdir -p ~/esp
git clone -b v5.5.6 --recursive --shallow-submodules --depth 1 https://github.com/espressif/esp-idf.git ~/esp/esp-idf
~/esp/esp-idf/install.sh esp32p4
```

### 2. Build the Mac app and firmware

```bash
git clone https://github.com/vinamarora8/sidebox.git
cd sidebox
```

If you're unsure which firmware settings your board needs, [check the chip revision](docs/firmware.md#esp32-p4-chip-revision) before building.

```bash
configurator/mac/build.sh
```

The first build takes a few minutes. It puts Sidebox in `~/Applications` and builds the firmware you'll flash next.

### 3. Flash the board once

Connect **USB TO UART** to your Mac. In the same Terminal window, find the board's serial port.

```bash
. ~/esp/esp-idf/export.sh
python -m serial.tools.list_ports -v
```

Look for **USB Single Serial**. Replace the example path below with the `/dev/cu.usbmodem…` path above that description. If you're unsure, unplug the board, check which port disappears and plug it back in.

```bash
idf.py -C firmware -p /dev/cu.usbmodem5C930130471 flash
```

If the board won't enter download mode, hold **BOOT**, tap **RESET**, release **BOOT** and run the flash command again.

### 4. Switch to USB OTG and open Sidebox

Move the cable to **USB OTG**. This port powers the screen and carries data both ways.

```bash
open ~/Applications/Sidebox.app
```

Sidebox installs a background helper on first launch. If macOS asks for permission to control an app you want to use, such as Spotify, click **Allow**.

Within a few seconds, Sidebox should say **Connected** and the widgets should appear on the board. If the screen still says **Waiting for the Mac**, [check the cable and helper](docs/troubleshooting.md#waiting-for-the-mac).

## Using Sidebox

Drag a widget from the left sidebar onto the screen. The default layout is full, so drop it on a widget of the same size to replace it, or drag one off the screen to make room. Click a widget to change its settings. Changes appear on the board as you make them.

- **Rotate the screen** in Settings (the gear). Choose the picture that matches where the cable comes out. The board restarts to turn the picture. If [the screen freezes](docs/troubleshooting.md#the-screen-freezes-while-its-turned), turn it back to upright.
- **Check what a widget needs** in its [folder](widgets/). Some need an app, a permission or a login on the Mac.
- **Quit Sidebox** when you're done editing. The helper keeps running and starts at login. To remove it, choose **Sidebox → Uninstall Helper…**. Opening Sidebox installs it again.

See the [Mac app guide](configurator/README.md#what-it-does) for keyboard shortcuts, accounts and [editing the layout by hand](configurator/README.md#editing-the-layout-by-hand).

## Updating

Each [release](https://github.com/vinamarora8/sidebox/releases/latest) includes `Sidebox.dmg`, a disk image with the Mac app, the helper and the firmware. You'll need a Mac with Apple silicon running macOS 26 or newer. You can update without ESP-IDF or a copy of the source code.

**Setting up a new board?** Follow the [Quick start](#quick-start) for the first flash.

1. Quit Sidebox. If you built it from source, delete the copy in `~/Applications` (the Applications folder in your home folder).
2. Download and open the latest disk image. The repository is private, so sign in to the [GitHub CLI](https://cli.github.com/) with an account that has access.

   ```bash
   gh release download --repo vinamarora8/sidebox --pattern Sidebox.dmg --dir /tmp --clobber
   open /tmp/Sidebox.dmg
   ```

3. Drag Sidebox onto the **Applications** shortcut. Click **Replace** if prompted.
4. **If you downloaded the disk image in a browser**, run the command below before opening Sidebox. Apple hasn't notarized Sidebox, so macOS blocks browser downloads. You should be able to skip this step if you used `gh`.

   ```bash
   xattr -dr com.apple.quarantine /Applications/Sidebox.app
   ```

5. Open Sidebox from `/Applications`.

### From source

The latest code on `main` can be newer than the latest release. To build it, keep ESP-IDF installed and quit Sidebox. If you installed Sidebox from the disk image, delete `/Applications/Sidebox.app` so you don't end up with two copies.

Run these commands from your `sidebox` folder on the `main` branch.

```bash
git pull --ff-only
configurator/mac/build.sh
open ~/Applications/Sidebox.app
```

### After either update

When you open the new version, Sidebox updates its helper automatically. If the firmware on the board differs from the one in the app, Sidebox offers to update it. Keep **USB OTG** connected and click **Update**. It takes about 25 seconds. If you choose **Later**, you can update from Settings. [A few cases still require USB TO UART](docs/firmware.md#when-to-flash-over-uart).

## Development

The [development guide](docs/development.md) explains how Sidebox works, how to run the simulator without a board and how to test your changes.
