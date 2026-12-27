# Developing Sidebox

You can work on the [design](../design/README.md), [simulator](#simulator) or [editor](../configurator/README.md#two-apps) without a board.

## Building Sidebox from source

The latest code on `main` can be newer than the [latest release](https://github.com/vinamarora8/sidebox/releases/latest). The build puts Sidebox in `~/Applications` (the Applications folder in your home folder). The [downloaded copy](../README.md#quick-start) goes in `/Applications`.

**Keep only one copy** since both use the same helper. If you're switching, quit Sidebox and move the old copy to the Trash.

### Tools

If you don't have Apple's Command Line Tools, run `xcode-select --install` in Terminal and finish the installation. You'll also need [Homebrew](https://brew.sh/).

Install the tools that the Mac app, the firmware and the simulator share.

```bash
brew install uv node cmake ninja ccache
```

For the Mac app, the firmware or the full test suite, also install ESP-IDF v5.5.6. It takes about 10 minutes and 2 GB.

```bash
brew install dfu-util
mkdir -p ~/esp
git clone -b v5.5.6 --recursive --shallow-submodules --depth 1 https://github.com/espressif/esp-idf.git ~/esp/esp-idf
~/esp/esp-idf/install.sh esp32p4
```

For the simulator and formatting checks, also install SDL and clang-format. You can skip both if you're only building Sidebox.

```bash
brew install sdl2-compat clang-format
```

If you don't have a checkout yet, clone the repo.

```bash
git clone https://github.com/vinamarora8/sidebox.git
cd sidebox
```

Run the rest of the commands in this guide from the root of the repo.

### Build and open Sidebox

```bash
configurator/mac/build.sh
open ~/Applications/Sidebox.app
```

The first build takes a few minutes. For a new board, continue with [Set up your sidebox](../README.md#3-set-up-your-sidebox).

### Update from source

Keep ESP-IDF installed. Quit Sidebox and run these commands on the `main` branch.

```bash
git pull --ff-only
configurator/mac/build.sh
open ~/Applications/Sidebox.app
```

Sidebox [updates the helper and offers to update the firmware](../README.md#updating) when you open it.

## Where things live

The Mac app saves the layout. A Python helper sends the layout and live data to the board over [USB](protocol.md). The firmware draws the screen with [LVGL](https://lvgl.io) and sends taps back to the Mac.

Each feature has a folder in [`widgets/`](../widgets/README.md) with its design, code, tests and docs. Its `widget.c` draws the widget on the board. Its `provider.py` runs in the helper, sends data as topics and handles actions from the widget. The feature's README describes its topics and actions.

| Directory | What's in it |
|---|---|
| [`design/`](../design/README.md) | Shared styles and the catalog of widget states |
| [`configurator/`](../configurator/README.md) | The layout editor and the Mac app that displays it |
| [`host/`](../host/) | Python helper and firmware updater, managed with [uv](https://docs.astral.sh/uv/) |
| [`ui/`](../ui/) | The screen around the widgets, backdrop and shared theme |
| [`sim/`](../sim/) | The same UI on the Mac with a fake helper |
| [`firmware/`](../firmware/) | ESP-IDF app, display and USB drivers, message framing and [firmware updates](firmware.md) |
| [`tools/`](../tools/) | Checks, [asset generation](#fonts-images-and-logo) and [product pictures](../tools/render/README.md) |

For a new feature, follow [Adding a widget](../widgets/README.md#adding-a-widget). [AGENTS.md](../AGENTS.md) has the architecture and workflow rules.

## Simulator

Build and open a 720×720 window with sample data.

```bash
cmake -S sim -B sim/build -G Ninja
cmake --build sim/build
sim/build/sidebox-sim --scene paused
```

Run `sim/build/sidebox-sim --help` for the available scenes. To try your own cover art, use a PNG and generate its blurred backdrop.

```bash
uv run --project host tools/make-backdrops.py cover.png backdrop.png
sim/build/sidebox-sim --art cover.png --backdrop backdrop.png
```

### Screenshots and touches

`--screenshot` renders one frame without opening a window. You can script touches before the screenshot. The simulator prints each action the UI sends, such as `action: spotify.next`.

```bash
sim/build/sidebox-sim --scene long --screenshot out.png
sim/build/sidebox-sim --tap 656,438 --tap 556,438 --screenshot out.png

# Swipe to the second page, and wait until it's there
sim/build/sidebox-sim --layout sim/layouts/pages.json --swipe 430,570,130,570 --wait 400 --screenshot out.png

# Hold for 200 ms and capture the animation 60 ms after release.
sim/build/sidebox-sim --touch 556,438,200,60 --screenshot out.png

# Catch the clock turning from 9:59 to 10:00.
sim/build/sidebox-sim --time 2026-12-14T09:59:59 --wait 550 --screenshot out.png

# Drag the volume rail up over one second.
sim/build/sidebox-sim --drag 80,400,80,267,1000 --screenshot out.png

# Move the widgets to another layout and tap play/pause in its new spot.
sim/build/sidebox-sim --layout sim/layouts/flipped.json --tap 416,368 --screenshot out.png
```

`--drag` also accepts a hold time and a delay after release, both in milliseconds, after the drag duration. `--layout` takes any [layout file](../configurator/README.md#editing-the-layout-by-hand).

Compare a widget against its [design](../design/README.md) and the whole screen against an [editor screenshot](../configurator/README.md#screenshots). The simulator reads the board's LVGL version from `firmware/dependencies.lock`. Keep the RGB565 color format and refresh period in `sim/lv_conf.h` in sync with `firmware/sdkconfig.defaults`.

## Mac helper

Sidebox bundles the helper, Python and its packages (about 100 MB). It runs without the repo. Once there's a board with our firmware, the app registers a [login item](../configurator/README.md#the-login-item) with `SMAppService`. `launchd` starts the helper at login and restarts it if it exits. The helper finds the board by its USB name and reconnects after a reboot or unplugging. Logs go to `~/Library/Logs/sidebox-host.log`.

To try helper or provider changes on a board, switch to your checkout.

```bash
host/login-item.sh status    # which helper is running, and from where
host/login-item.sh dev       # use this checkout, also to switch worktrees
host/login-item.sh restart   # after editing the checkout's code
host/login-item.sh logs      # follow the log
host/login-item.sh start     # use Sidebox's helper again
```

Only one helper can talk to the board. To run it in a terminal, stop the background one first.

```bash
host/login-item.sh stop
uv run --project host sidebox-host
```

Both `dev` and `stop` last until `start` or the next login. You can also switch back in Settings in either app. When you [rebuild and open Sidebox](#update-from-source), it restarts the bundled helper only if the helper or its dependencies changed. If you stopped it or switched to a checkout, the update waits until the next start.

## Tests

Run just the tests for what you're changing. Use `-k` to select by name.

```bash
uv run --project host pytest host/tests                    # helper
uv run --project host pytest sim/tests                     # board UI
uv run --project host pytest sim/tests -k player           # one widget
uv run --project host pytest sim/tests -k "drag and rail"  # both words in the name
uv run --project host pytest sim/tests -n 8                # 8 workers instead of 4
```

See [editor and Mac app tests](../configurator/README.md#tests) and [testing one widget](../widgets/README.md#testing-one-widget). The simulator tests build it first, treating warnings in our code as errors. They replay touches and check the actions sent or compare two screenshots. If they differ, the failure tells you where to find both. The tests also render each scene to `sim/build/screens/` for visual inspection.

Use a branch and a PR for each change. Before pushing, run [`tools/check.sh`](../tools/check.sh) unless only Markdown changed. It checks formatting, runs all tests and builds the firmware. Use `tools/check.sh --fix` to apply formatting first.

## Build caches

The first firmware build compiles ESP-IDF and LVGL. The first simulator configure downloads LVGL and cJSON. All worktrees share two caches to speed up later builds.

- **Compiled files** for both builds go through [ccache](../tools/ccache.cmake) if installed. It evicts old files at its size limit (5 GB by default).
- **Simulator dependencies** live in `~/Library/Caches/sidebox/<name>-<version>`. Never edit them. A change there affects every worktree's simulator. You can remove old versions to reclaim space (about 300 MB per LVGL version).

If the simulator and board disagree, or only the simulator fails to link, check `git -C ~/Library/Caches/sidebox/lvgl-v<version> status` with the version from `firmware/dependencies.lock`. The board uses a separate copy in `firmware/managed_components/`. If the cached copy changed, remove it and configure the simulator again to download a clean copy.

If a build can't find `ccache` after you uninstalled it, remove `sim/build` and `firmware/build` and rebuild.

To reset both caches, wait until nothing is building. **This also clears ccache for other projects.**

```bash
rm -rf ~/Library/Caches/sidebox && ccache -C
```

## Fonts, images and logo

The builds run [`make-fonts.py`](../tools/make-fonts.py) and [`make-images.py`](../tools/make-images.py) to convert the design's fonts, symbols and drawn icons for LVGL. The first font conversion downloads dependencies through uv and Node. Only run [`make-inter.py`](../tools/make-inter.py) when changing the design's text font. The board's text fonts cover ASCII, so the helper strips accents (`Beyoncé` becomes `Beyonce`) and replaces unsupported characters with `?`.

The logo is [`assets/icon.svg`](../assets/icon.svg). The waiting screen uses [`assets/logo_240.png`](../assets/logo_240.png), rendered at 240 px and dithered to keep the glow smooth in 16-bit color. To change the waiting screen, replace that PNG and [rebuild the firmware](firmware.md#build-and-update-from-a-checkout). The firmware embeds it as-is and [decodes it into PSRAM](../firmware/main/png_image.c) at boot.
