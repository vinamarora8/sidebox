<h1>
<img src="assets/icon.svg" width="128" height="128" align="left" alt="">
sidebox
</h1>

A touchscreen macropad and live dashboard for your Mac.

[Quick start](#quick-start) · [Using Sidebox](#using-sidebox) · [Updating](#updating) · [Troubleshooting](docs/troubleshooting.md) · [Development](docs/development.md)

<img src="assets/hero.jpg" width="100%" alt="The sidebox on a desk, next to a keyboard">

See what's playing, adjust the volume or mute your mic without switching windows. Choose the widgets in the Mac app and drag them where you want them on the 4″ screen.

## Quick start

You'll need a Mac running **macOS 26 or newer**, a [Waveshare ESP32-P4-WIFI6-Touch-LCD-4B](https://docs.waveshare.com/ESP32-P4-WIFI6-Touch-LCD-4B) ([Amazon](https://www.amazon.com/dp/B0FBRHYH2G)) and one **USB-C data cable**.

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
configurator/mac/build.sh
```

The first build takes a few minutes. It puts Sidebox in `~/Applications` with the firmware for the board.

### 3. Set up your sidebox

In Finder, open **Sidebox** from `~/Applications`. If no sidebox has ever connected to this Mac, you'll see **Set up your sidebox**.

If your board already runs Sidebox, use **USB OTG** to skip the installation. For a new board, follow the instructions in the app.

1. Connect the board to your Mac using the port marked **USB TO UART**. If macOS asks to connect an accessory, click **Allow**.
2. When Sidebox says **USB device found**, click **Install**. Sidebox checks the chip before replacing the software on the board. Installation takes about 30 seconds.
3. When Sidebox says **Now move the cable**, move it to **USB OTG**. Leave it there for everyday use.

Once the board has the firmware, Sidebox installs its background helper. macOS may tell you about a new background item. If it asks for permission to control an app you use, such as Spotify, click **Allow**.

When you see **Your sidebox is ready**, click **Choose widgets**. If something goes wrong, see [Setting up a new board](docs/troubleshooting.md#setting-up-a-new-board).

If you've already used a sidebox on this Mac, choose **Sidebox → Install or Reinstall Firmware…** in the menu bar to [set up a second or replacement board](docs/firmware.md#when-to-flash-over-uart).

## Using Sidebox

Drag a widget from the left sidebar onto the screen. The default layout is full, so drop it on a widget of the same size to replace it, or drag one off the screen to make room. Click a widget to change its settings. Changes appear on the board as you make them.

- **Rotate the screen** in Settings (the gear). Choose the picture that matches where the cable comes out. The board restarts to turn the picture. If [the screen freezes](docs/troubleshooting.md#the-screen-freezes-while-its-turned), turn it back to upright.
- **Check what a widget needs** in its [folder](widgets/). Some need an app, a permission or a login on the Mac.
- **Quit Sidebox** when you're done editing. The helper keeps running and starts at login. To remove it, choose **Sidebox → Uninstall Helper…**. Opening Sidebox installs it again.

See the [Mac app guide](configurator/README.md#what-it-does) for keyboard shortcuts, accounts and [editing the layout by hand](configurator/README.md#editing-the-layout-by-hand).

## Updating

`Sidebox.dmg` is a disk image with the Mac app, the helper and the firmware. You'll need a Mac with Apple silicon running macOS 26 or newer. You can update without ESP-IDF or a copy of the source code.

**Setting up a new board?** Follow the [Quick start](#quick-start) for the first flash.

1. Quit Sidebox. If you built it from source, delete the copy in `~/Applications` (the Applications folder in your home folder).
2. Go to the [latest release](https://github.com/vinamarora8/sidebox/releases/latest). Under **Assets**, click `Sidebox.dmg` to download it.
3. Open `Sidebox.dmg` and drag Sidebox onto the **Applications** shortcut. Click **Replace** if prompted.
4. Open Sidebox from **Applications**. Apple hasn't notarized Sidebox, so macOS blocks it the first time. Close the warning.
5. Go to **System Settings > Privacy & Security** and scroll down to **Security**. Click **Open Anyway** and enter your Mac login password to confirm.

[Open Anyway](https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unknown-developer-mh40616/mac) is available for about an hour after you try to open Sidebox. You may need to repeat steps 4 and 5 for each new version.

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

## License

Sidebox is licensed under the [Apache License 2.0](LICENSE). Copyright 2026 Vinam Arora.

The fonts in [design/fonts](design/fonts/) have their own licenses, which you'll find next to each font. Product names and logos in the widgets, such as Slack's, belong to their owners and aren't covered by the Apache License.
