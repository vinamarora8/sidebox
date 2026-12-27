<h1>
<img src="assets/icon.svg" width="128" height="128" align="left" alt="">
sidebox
</h1>

A touchscreen macropad and live dashboard for your Mac.

[Quick start](#quick-start) · [Using Sidebox](#using-sidebox) · [Updating](#updating) · [Troubleshooting](docs/troubleshooting.md) · [Development](docs/development.md)

<img src="assets/hero.jpg" width="100%" alt="The sidebox on a desk, next to a keyboard">

See what's playing, adjust the volume or mute your mic without switching windows. Choose the widgets in the Mac app and drag them where you want them on the 4″ screen.

## Quick start

You'll need a Mac with **Apple silicon** running **macOS 26 or newer**, a [Waveshare ESP32-P4-WIFI6-Touch-LCD-4B](https://docs.waveshare.com/ESP32-P4-WIFI6-Touch-LCD-4B) ([Amazon](https://www.amazon.com/dp/B0FBRHYH2G)) and one **USB-C data cable**.

> [!IMPORTANT]
> Sidebox only works with **v1.x** of the ESP32-P4 chip for now. Waveshare also sells the same board with [v3.x](docs/troubleshooting.md#its-chip-isnt-supported). Sidebox checks the chip before it writes anything to the board.

### 1. Install Sidebox

[Download Sidebox.dmg](https://github.com/vinamarora8/sidebox/releases/latest/download/Sidebox.dmg) from the [latest release](https://github.com/vinamarora8/sidebox/releases/latest). The Mac app includes the helper and the firmware for the board.

Open `Sidebox.dmg` and drag **Sidebox** onto the **Applications** shortcut. Wait for the copy to finish. The helper runs from inside the app, so don't open Sidebox from the disk image.

### 2. Open Sidebox

In Finder, open **Sidebox** from **Applications**. Apple hasn't notarized Sidebox, so macOS blocks it the first time you open it.

1. Close the warning.
2. Go to **System Settings > Privacy & Security** and scroll down to **Security**.
3. Click **Open Anyway** and enter your Mac login password to confirm.

[Open Anyway](https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unknown-developer-mh40616/mac) is available for about an hour after you try to open Sidebox.

### 3. Set up your sidebox

If no sidebox has ever connected to this Mac, you'll see **Set up your sidebox**.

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

1. Quit Sidebox and [download the latest Sidebox.dmg](https://github.com/vinamarora8/sidebox/releases/latest/download/Sidebox.dmg).
2. Open `Sidebox.dmg` and drag **Sidebox** onto the **Applications** shortcut. Click **Replace** if asked.
3. Open Sidebox from **Applications**. You may need to click [Open Anyway](#2-open-sidebox) again.

When you open the new version, Sidebox updates its helper automatically. If the firmware on the board differs from the one in the app, Sidebox offers to update it. Keep **USB OTG** connected and click **Update**. It takes about 25 seconds. If you choose **Later**, you can update from Settings. [A few cases still require USB TO UART](docs/firmware.md#when-to-flash-over-uart).

## Development

The [development guide](docs/development.md) explains how to [build Sidebox from source](docs/development.md#building-sidebox-from-source), run the simulator without a board and test your changes.

## License

Sidebox is licensed under the [Apache License 2.0](LICENSE). Copyright 2026 Vinam Arora.

The fonts in [design/fonts](design/fonts/) have their own licenses, which you'll find next to each font. Product names and logos in the widgets, such as Slack's, belong to their owners and aren't covered by the Apache License.
