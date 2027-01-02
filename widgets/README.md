# Widgets

Everything about a widget is in here: one folder per feature, with its design, its code for the board and for the Mac, its tests and its docs. To find out what a widget does, what it needs and what can be set, open its folder: GitHub shows its README below the files.

A folder can have several widgets, if they are about the same thing. `volume/` has the rail and the mute button.

What the widgets share is somewhere else: the look in [`design/`](../design/README.md), the board's UI around them in `ui/`, the helper in `host/`, the simulator in `sim/`, and the editor in [`configurator/`](../configurator/README.md). Widgets don't use each other's files.

## What's in a folder

The files have the same names in every folder, because that's how they are found.

| File | What it is | Needed? |
|---|---|---|
| `README.md` | What it does, what it needs on the Mac, its settings, and its part of the [protocol](../docs/protocol.md) | Yes |
| `design.js`, `design.css` | How it looks and moves, with all its states, and its name and settings in the editor. `widget.c` follows it. See [`design/README.md`](../design/README.md) | Yes |
| `widget.c` | The board's part: a `ui_widget_t` per widget. It also runs in the simulator, so it has no platform code. See [`ui/widget.h`](../ui/widget.h) | Yes |
| `provider.py` | The Mac's part: one `Provider`. See [`providers/base.py`](../host/sidebox_host/providers/base.py), and [`per_widget.py`](../host/sidebox_host/providers/per_widget.py) next to it if settings change what a widget shows, and [`fetched.py`](../host/sidebox_host/providers/fetched.py) if getting it is slow | Yes |
| `fake.c` | Stands in for the provider in the simulator, with sample data. See [`sim/fake.h`](../sim/fake.h) | Yes |
| `test_board.py` | Tests `widget.c` in the simulator: its scenes, its touches, and several copies of it | If it has scenes or can be touched |
| `test_provider.py` | Tests `provider.py` | If there's logic in it |
| `test_editor.py` | Tests what its settings change in the editor | If it has settings |
| `layouts/` | Layouts for its tests | If they need their own |
| Any other `.py` | Code that only its provider uses, e.g. `slack/icons.py`, with its tests in `test_icons.py`. An image that it needs is next to it | No |

## Who picks up what

Nothing is registered, except for the folder's name in [`design/list.js`](../design/list.js).

| File | Who uses it | How it's found | If it's missing or wrong |
|---|---|---|---|
| `design.js`, `design.css` | Catalog and editor | By the folder's name in `design/list.js` | The editor's tests fail if one of the files or the name in the list is missing, if a widget isn't in all of `WIDGETS`, `CATALOG` and `EDITOR`, or if [the code doesn't agree](#what-has-to-match) |
| | Mac app | `configurator/mac/build.sh` packs these two files from every folder | The app's tests fail if they aren't the ones in the list |
| | Firmware and simulator, for its [drawn icons](#drawn-icons) | `ui/images.cmake` looks for new designs in every build. `tools/make-images.py` then takes every `<svg>` with a `data-board-image` in it | If one can't be converted, both builds fail, and say where it is. An icon without any `data-board-image` is left out, so a `widget.c` that uses it doesn't link |
| `widget.c` | Firmware and simulator | `ui/widgets.cmake` looks for new ones in every build. `tools/make-widget-list.py` then takes every line that starts with `const ui_widget_t <name> = {` | Without such a line, both builds fail. Without the file, the board leaves the widget's place empty, and the tests of the helper and the editor fail |
| An icon in `widget.c` | Firmware and simulator | `tools/make-icon-list.py` takes every `THEME_ICON(46, "\uF198")`, and `tools/make-fonts.py` puts them into the fonts. See [below](#an-icon-from-font-awesome) | Both builds fail, and say which icon it is |
| `provider.py` | Helper | `find()` in `host/sidebox_host/providers/__init__.py`, when it starts | Without one, the widget stays empty, and the helper's tests fail. One that can't be imported stops the whole helper, so *no* widget works |
| | Mac app | `configurator/mac/pack.py` packs each folder's `.py` files except `test_*.py`, and its `.png` files | The app's tests import every provider with the packed Python. Add any new kind of file the helper needs to `pack.py` |
| `fake.c` | Simulator | `sim/CMakeLists.txt` looks for new ones in every build, and expects a `fake_<folder>` in each | With another name, the simulator doesn't link. If no fake is for one of the widgets, the simulator's tests don't start, and say which one |
| `test_board.py` | `pytest sim/tests` | By its name | See the next row |
| `test_editor.py` | `pytest configurator/tests` | By its name | See the next row |
| Any other `test_*.py` | `pytest host/tests` | By its name | A typo like `test_baord.py` ends up here, and fails. Without `test_` in front, a file never runs |

No other `.c` file is built, and nothing checks the README.

## What has to match

A folder, its widgets and its provider each have a name, and these can all be different: `player/` has the widget `player` and the provider `spotify`, and `volume/` has the widgets `rail` and `mute` and the provider `volume`.

- **The folder's name** is also in `design/list.js` and in `fake_<folder>`. It has to work as a name in C and in Python, so no hyphens.
- **A widget's `type`** is the same in `widget.c`, `design.js` (`WIDGETS`, `CATALOG` and `EDITOR`), the class in `design.css`, `widgets` in `provider.py`, `.widgets` in `fake.c`, and every layout.
- **The provider's `name`** is the same in `provider.py` and `fake.c`, and its topics and actions start with it. No other provider has it.
- **A part that's dragged itself,** like a seek bar, has `data-own-drags` in `design.js` and `UI_FLAG_OWN_DRAGS` in `widget.c`. Without them, a sideways drag on it goes to another page.

The design and the code also say two things twice. The editor's tests compare them for every widget, and say which one is different:

- **A widget's size** is the same in `design.css` and `widget.c`. The tests read `.w` and `.h` from the source, so each is a number, or a `#define` with one in the same file.
- **A setting's `name`** in `design.js` is also a string in `provider.py`. The tests only look for the string, so they don't notice if it's only somewhere else in there. A menu's name, for example, is also in `choices`.

**A number that `widget.c` or `fake.c` shares with the Python code**, like the size of an image, has the same name in all of them. The helper's tests then compare it (`host/tests/test_constants.py`). They only find a `#define` or a Python constant at the start of a line, with a plain number or a product of them (`32 * 1024`). So write it like that: one with a type (`SIDE: int = 68`), a suffix (`68u`) or in hex can be missed.

Nothing else about how a widget looks is compared, so [do that yourself](#comparing-it-with-its-design).

Three more things to look out for:

- **The design of all widgets is loaded into the same page.** If two scripts have a `const` with the same name, the second script doesn't run, and nearly all of the editor's tests fail with "Can't create duplicate variable". The classes in the stylesheets are shared too.
- **All widgets are linked into one program,** so each `ui_widget_t` and each image of a [drawn icon](#drawn-icons) needs a name of its own. Everything else in `widget.c` is `static`, except for what a copy keeps about itself: that's in its `state` (see `ui/widget.h`).
- **The `now` in `tick()` stands still while the Mac sleeps.** That's right for how often to look something up. For time that goes on, like a countdown, use `time.clock_gettime(time.CLOCK_MONOTONIC)`.

## Settings

A widget's settings are in `EDITOR` in its `design.js`, in groups with one row per setting. The comments in [`design/theme.js`](../design/theme.js) describe every field. There are four kinds:

| `kind` | What's in the layout | Example |
|---|---|---|
| `switch` | `true` or `false` | `claude/` |
| `menu` | The `value` of the option, which is a string | The workspace in `slack/` |
| `color` | The name of the color, as in `design/theme.css` | The badges in `github/` |
| `image` | The name of one of the user's own images | The icon in `slack/` |

- **The options of a menu** are in `design.js`, and so is the default one (`byDefault`). Choosing that one takes the setting out of the layout, so the provider needs the same default. The menu in `github/` is one of these.
- **If only the Mac knows the options,** they come from the provider (`choices` in [`providers/base.py`](../host/sidebox_host/providers/base.py)), like the workspaces in `slack/`. The menu in the Mac app has them once the helper has run. The first option is then always `unset`, which only has a label: the setting isn't in the layout.
- **A setting can be anything,** since the layout is a file that can be edited by hand. The provider takes the default for what it doesn't know.
- **If a setting changes how the widget looks,** `stateOf()` shows that in the editor.

The widget's `name` and `about` each have to fit on one line in the library. The editor's tests fail if they don't.

Keep help texts to one short sentence. Menu options go in their natural order, with the default wherever it falls. Gray out a setting that does nothing right now.

## Adding a widget

Copy the folder that's the most like it, and rename everything in there. Then go through it in this order:

1. **Design:** `design.js` and `design.css`, and the folder's name in `design/list.js`, next to related ones. The widget is then in the catalog and the editor, also without any of the other files.
2. **Protocol:** the README, with its topics, actions and settings. Both sides follow it.
3. **Board:** `widget.c`, with the numbers from the design, `fake.c` and `test_board.py`. [Compare it with its design](#comparing-it-with-its-design) in the simulator.
4. **Mac:** `provider.py` and `test_provider.py`. The settings are applied here, and what they change in the editor is in `test_editor.py`. If the widget shows an image, `rgb565()` in [`pixels.py`](../host/sidebox_host/pixels.py) makes the pixels for the board.
5. **The real thing:** [put the firmware on the board](../docs/firmware.md#build-and-update-from-a-checkout), then [build and open Sidebox](../configurator/README.md) again. It updates the helper. Then drag the widget onto the screen. To try further changes to a provider, use `host/login-item.sh dev` once, then `host/login-item.sh restart` after each change. Switch back with `host/login-item.sh start`.

A PR for a widget stays in its folder, plus its line in `design/list.js`. If it changes anything else, the PR says why. The usual reasons are:

- **A new size for icons from Font Awesome:** it goes into `ICON_SIZES` in `tools/make-fonts.py`, `ui/fonts.cmake` and `ui/theme.h`. A new icon in one of the sizes that are there [stays in the folder](#an-icon-from-font-awesome).
- **A place on the screen from the start:** that's in `host/sidebox_host/default_layout.json`. A widget works without one.

## Opening a panel

LVGL clips a widget to its own rectangle, plus a little room around it (`THEME_ROOM`). For anything bigger, like a list or a slider that appears while you hold a button, a widget opens a panel. It's an empty area on top of the other widgets, and what's in it is up to the widget:

```c
static const ui_panel_t panel = {
    .w = 392,
    .h = 322,
    .create = create_panel, // builds it, with theme_panel() for the usual look
    .closing = fade_out,    // optional: starts an animation
    .closing_ms = 160,      // how long that takes
    .closed = panel_closed, // optional: its objects are gone
};

ui_open_panel(button, &panel); // in an event of the widget
```

- **The shell** (`ui/panel.c`) centers it on the widget, as far as the screen's margins allow. It keeps touches from the widgets under it, and closes it after a touch around it, or after 10 seconds without one. To close it earlier, call `ui_close_panel()`.
- **The widget** decides everything about how it looks. A panel is see-through by itself, and it doesn't dim the others or hide the widget's button, which is usually under it. To fade it in and out, there's `theme_fade()`.
- **It can be gone without `closing`,** e.g. when the layout changes. `closed` is always called, so forget the panel's objects there.
- **Its messages** still go to `on_message()`, with the same `state`. So check there if the panel is open before you change its objects.

The comments in [`ui/widget.h`](../ui/widget.h) have the details, and [`sim/opener.c`](../sim/opener.c) is a small example that only the simulator has.

## An icon from Font Awesome

A widget names its icons at the top of its `widget.c`, each with its size and its codepoint:

```c
#define LOGO THEME_ICON(46, "\uF198")
```

Then `theme_button()`, `theme_glass_button()` or `theme_icon()` shows it. There's nothing else to do: the builds find it, and add it to the font of that size.

- The sizes are 36, 46 and 72px.
- The codepoint is on the icon's page on [fontawesome.com/v5](https://fontawesome.com/v5/search?m=free). The repo has the free icons of version 5.9.
- The build only finds icons that are written exactly like this. With anything else that would be an empty box on the board, it fails: another size, a codepoint that Font Awesome doesn't have, or one of LVGL's names (`LV_SYMBOL_PLAY`).
- Two widgets can have the same icon. Each names it on its own.

In `design.js`, the same icon is an `<svg>`. This prints it, from the same font as on the board:

```bash
tools/icon-svg.py F198 46
```

## Drawn icons

An icon that isn't from Font Awesome is drawn in `design.js`, as an `<svg>`. The builds convert it for the board, so it's only drawn once. Each part of it has the name of its image there in `data-board-image`:

```html
<svg width="54" height="54" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
  <path data-board-image="speaker_body" d="M3 9.5h3l4-3.5v12l-4-3.5h-3z" fill="currentColor"/>
  <path data-board-image="speaker_cross" d="M15.5 9.25l5.5 5.5M21 9.25l-5.5 5.5"/>
</svg>
```

`widget.c` uses the images by the same names:

```c
LV_IMAGE_DECLARE(speaker_body);
LV_IMAGE_DECLARE(speaker_cross);
```

- All images of an icon are as big as the whole `<svg>`, so they make up the icon when they are on top of each other. Each can be shown, hidden or faded on its own.
- They only have the shape. `widget.c` picks the color, and nothing from `design.css` is in them.
- A part is whatever is directly in the `<svg>`, so a `<g>` is one image. Every part needs a name, or the build fails.
- The `<svg>` is read from the script without running it, so it can't have a `${...}` in it.
- An `<svg>` without any `data-board-image` isn't converted. That's right for an icon from Font Awesome, which is in a font on the board.

## Testing one widget

Each suite also runs the tests in here that are for it, and `-k` picks the ones of one widget:

```bash
uv run --project host pytest host/tests -k slack                          # the provider
uv run --project host pytest sim/tests -k slack                           # the board
uv run --project host --group browser pytest configurator/tests -k slack  # the settings in the editor
```

- Always start from the suite's folder, like here. `pytest widgets/slack` doesn't work, since each suite has its own setup.
- `-k` picks every test with that word in its name or its folder's, so also some that aren't in here.
- `sim/tests` has two tests that every widget gets by itself: two copies look the same, and removing them frees all their memory. They go by its `type`, so for all of `volume/` it's `-k "volume or rail or mute"`.
- The tests that check every design at once aren't among them. For a new widget, run all of `configurator/tests` (~25 seconds).
- If a test fails, the path in pytest's summary is wrong, e.g. `sim/slack/test_board.py`. The file is `widgets/slack/test_board.py`.

## Comparing it with its design

Open the catalog and click the widget's name, which shows all its states. Then take a picture of it in the simulator, and one in the editor:

```bash
open design/index.html
sim/build/sidebox-sim --layout widgets/slack/layouts/slack.json --screenshot board.png
configurator/tests/screenshot.py editor.png --layout widgets/slack/layouts/slack.json
```

A run of the simulator ends after ~16 seconds at most, so a state that takes longer needs a scene in `fake.c`. Compare the two pictures closely: text is often a pixel higher or lower on the board.

Running the simulator's tests builds `sidebox-sim`. It also makes a layout with two of every widget in `sim/build/pairs/`, for the ones that don't have their own, and saves a picture of every scene in `sim/build/screens/`.
