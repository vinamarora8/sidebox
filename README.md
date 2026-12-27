<h1>
<img src="assets/icon.svg" width="128" height="128" align="left" alt="">
sidebox
</h1>

A touchscreen macropad and live dashboard for your Mac.

[Quick start](#quick-start) · [Using Sidebox](#using-sidebox) · [Updating](#updating) · [Troubleshooting](docs/troubleshooting.md) · [Development](docs/development.md)

<img src="assets/hero.jpg" width="100%" alt="The sidebox on a desk, next to a keyboard">

Adjust the volume or mute your mic without switching windows. Drag widgets onto the 4″ screen in the Mac app.

## Quick start

> [!IMPORTANT]
> **Before you buy**, ask the seller to confirm that the [Waveshare ESP32-P4-WIFI6-Touch-LCD-4B](docs/firmware.md#hardware) (SKU 31416) has both an **ESP32-P4 v1.x** chip and an **ST7703** display controller. The listing doesn't tell you which versions you'll get. Sidebox checks the chip before installing, but it can't check the display. With a JD9365DA, installation can succeed and the screen stays black.

You'll also need a USB-C data cable and a Mac running **macOS 26 or newer**. We've only tried Apple silicon.

### 1. Install the tools

Build Sidebox from source in Terminal. Run one step at a time.

1. Run `xcode-select --install` for Apple's Command Line Tools, and wait until they're installed. You need the macOS 26 SDK. If you already have the tools, check System Settings → General → Software Update. Full Xcode is optional.
2. Install [Homebrew](https://brew.sh/) if you don't have it. Follow the instructions it prints at the end.
3. Install the build tools and ESP-IDF v5.5.6, the toolkit for the board. ESP-IDF takes about 10 minutes and 3.5 GB.

```bash
brew install uv node cmake ninja dfu-util &&
  mkdir -p ~/esp &&
  git clone -b v5.5.6 --recursive --shallow-submodules --depth 1 https://github.com/espressif/esp-idf.git ~/esp/esp-idf &&
  ~/esp/esp-idf/install.sh esp32p4
```

When you see `All done!`, continue below. The build runs `export.sh` for you.

### 2. Build the Mac app and firmware

This downloads `main` into `~/sidebox` and builds the app with the board's firmware. The first build takes about 5 minutes on an M4 Pro, and uses about 800 MB.

```bash
git clone -b main https://github.com/vinamarora8/sidebox.git ~/sidebox &&
  cd ~/sidebox &&
  configurator/mac/build.sh
```

You should see `Built` followed by the path to `Sidebox.app`. If installation or the build fails, see [Troubleshooting](docs/troubleshooting.md#building-sidebox).

### 3. Set up your sidebox

In Finder, press Shift-Command-G, enter `~/Applications` and press Return. Open **Sidebox** there. The `~` means your home folder.

If your board already runs Sidebox, use **USB OTG** and skip the installation. For a new board, follow **Set up your sidebox**.

1. Connect your Mac to the port marked **USB TO UART**. If macOS asks to connect an accessory, click **Allow**.
2. When you see **USB device found**, check that it's your Waveshare board and click **Install**. This replaces the software on the board and takes about 30 seconds.
3. When you see **Now move the cable**, move it to **USB OTG**. Leave it there for everyday use.

Sidebox installs a background helper. If macOS asks for permission to control Spotify, click **Allow** to use the player.

When you see **Your sidebox is ready**, click **Choose widgets**. The helper sends your changes to the board, keeps running when you quit Sidebox and starts at login.

[Setup problems](docs/troubleshooting.md#setting-up-a-new-board) · [Set up another board or reinstall](docs/troubleshooting.md#reinstalling-the-firmware)

## Using Sidebox

The first page is full. Click **+** below the screen to add a page, then drag a widget onto it from the left sidebar. Swipe sideways on the board to see it. To replace a widget, drop one of the same size on it. Click a widget to change its settings.

- **Set up a widget** by opening its [folder](widgets/) and reading **What it needs**. For example, the [GitHub button](widgets/github/README.md#what-it-needs) needs `gh` and a login.
- **Rotate the screen** in Settings (the gear). Choose the picture that matches where the cable comes out. The board restarts.

See the [Mac app guide](configurator/README.md#what-it-does) for shortcuts, accounts and [editing the layout by hand](configurator/README.md#editing-the-layout-by-hand).

## Updating

The app and helper run without the source code or ESP-IDF. Keep both for updates. Quit Sidebox and run this in Terminal.

```bash
cd ~/sidebox &&
  git pull --ff-only &&
  configurator/mac/build.sh
```

Open Sidebox again. It updates the helper and offers to update the board if the firmware differs. Keep **USB OTG** connected and click **Update** (about 25 seconds). If you choose **Later**, update from Settings.

## Uninstalling

Choose **Sidebox → Uninstall Helper…** and click **Uninstall**. Sidebox quits. Drag it from `~/Applications` to the Trash. Opening it again reinstalls the helper.

Your layout, images and Spotify login stay in `~/Library/Application Support/sidebox`. The log stays in `~/Library/Logs/sidebox-host.log`. The source code and tools stay too. Other projects may use `~/esp` and `~/.espressif`.

## Development

See the [development guide](docs/development.md) to run the simulator without a board and test your changes.

## License

Sidebox is licensed under the [Apache License 2.0](LICENSE). Copyright 2026 Vinam Arora.

The fonts in [design/fonts](design/fonts/) have their own licenses, which you'll find next to each font. Product names and logos in the widgets, such as Slack's, belong to their owners and aren't covered by the Apache License.
