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

A new board needs its first firmware from a build on your Mac, so you'll build Sidebox from source. After that, you can [update](#updating) without building. If you don't have Apple's Command Line Tools, run `xcode-select --install` in Terminal and finish the installation. You'll also need [Homebrew](https://brew.sh/).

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

Every release has a disk image with the Mac app, the helper and the firmware, for Macs with Apple silicon. You don't need ESP-IDF or a checkout for it.

1. Quit Sidebox. If you built it yourself, delete `~/Applications/Sidebox.app`, so there aren't two.
2. Download the latest release with the [GitHub CLI](https://cli.github.com/) and open it.
   ```bash
   gh release download --repo vinamarora8/sidebox --pattern Sidebox.dmg --dir /tmp --clobber
   open /tmp/Sidebox.dmg
   ```
3. Drag Sidebox onto Applications, and replace the one that's there. Then open it from Applications.

> [!NOTE]
> Sidebox isn't notarized by Apple, so macOS blocks a copy that a browser downloaded. If you didn't use `gh`, run `xattr -dr com.apple.quarantine /Applications/Sidebox.app` before you open it.

Sidebox updates its helper and offers to update the firmware if it differs. Leave **USB OTG** connected and click **Update**. It takes about 25 seconds. If you choose **Later**, you can update from Settings. [A few cases still need UART](docs/firmware.md#when-to-flash-over-uart).

### From source

To update to the latest code on `main` instead, quit Sidebox and run these commands from your `sidebox` folder. They put it into `~/Applications`, so delete the copy in `/Applications` if you have one. Keep ESP-IDF installed for future builds.

```bash
git pull --ff-only
configurator/mac/build.sh
open ~/Applications/Sidebox.app
```

## Development

The [development guide](docs/development.md) explains how Sidebox works, how to run the simulator without a board and how to test your changes.
