# Configurator

Use Sidebox to choose widgets, arrange them on pages and change their settings. The app saves your layout on the Mac. Its [background helper](../docs/development.md#mac-helper) sends each change to the board and keeps running when you quit the app.

See the [quick start](../README.md#quick-start) to build the app and set up a board. To work on the editor, see [Sidebox Dev](#two-apps).

## What it does

- Drag a widget, and the others move out of the way. A dashed outline shows where it will land. Let go anywhere off the screen, except on the row of pages, and the widget is gone. Press Esc, and nothing changes.
- The **library** on the left lists every widget, always in the same order. The ones on the screen are dimmed and say how many there are, and the others say what they do. Drag one onto the screen to add it. That always gives a new one with the default settings, so there can be several of each.
- The default layout fills the whole screen, so there's no room to add something. But a new widget can be dropped on one of the same size, which is then off the screen. Or it goes on another page.
- **Pages** are in the row below the screen, as small pictures. You swipe between them on the sidebox, and dots at the bottom of its screen show which one it is.
  - Click one to slide to it, drag it sideways to move it, or click + for a new one. There can be 10.
  - Swipe sideways over the screen with two fingers to go to the next or previous one. The pages stay with your fingers until you lift them.
  - Drag a widget onto one to move it there. It goes wherever there's room. To choose the place, hold it there for a moment: the page opens.
  - With more than one page, point at one and click the cross on its corner to remove it. With the keyboard, Delete does that. Its widgets go with it, and Undo brings them back.
  - A new page isn't saved until there's a widget on it. Until then, it's gone if you change the file by hand.
  - The library says which pages a widget is on.
- Tab goes from widget to widget, and the arrow keys move the one with the focus. Delete takes it off the screen. Enter in the library puts a new widget on the screen.
- Click a widget on the screen, and the **settings** on the right are for that one, e.g. what the badges of a GitHub button count. With the keyboard, Enter goes there and Esc goes back. What each setting does is in the widget's folder in [`widgets/`](../widgets/).
  - Click the **Player** to turn **Use blurred artwork** on or off. All players share this choice. Turning it off keeps the cover on the player alone. The editor shows a sample track.
- Every change is saved right away. If that fails, the page says so and keeps the change. "Try again" or the next change saves it.
- The **toolbar** has Settings (the gear) and Undo. They're greyed out when there's nothing to do for them. Undo is also in the Edit menu, and Settings is in the app's own menu, above **Install or Reinstall Firmware…**, which [does that over USB TO UART](#setting-up-a-new-board). Cmd-, is Settings and Cmd-Z is Undo.
- The two sidebars go up to the top of the window, like in other Mac apps. The space around the window's buttons moves the window.
- Under the window's title is the **status**. "Connected" or "Not connected" has " · Dev helper" after it when a checkout's helper is running. "Helper stopped (start from settings)" means there's no background helper and the board isn't connected either. "Updating…" and "Not saved" take precedence.
- **Settings** opens a dialog with what's about the sidebox itself, and not about one widget. Rotation, the FPS counter and the background are saved right away and can be undone. Esc closes it, and so does Enter, unless another button has the focus. In a small window, what's between its title and Done scrolls.
  - **Rotation:** for when the sidebox stands another way round. The four buttons show it from the front, with its cable on the right (0 degrees), at the top (90), on the left (180) or at the bottom (270). The page stays upright. The sidebox [restarts](../docs/protocol.md#layout) to do that.
  - **FPS counter:** shows how many frames per second the sidebox draws, in the top right corner of its screen. It's off by default. The page doesn't show it.
  - **Background:** the color behind the widgets, when there's no artwork. It's `#07080b` by default, nearly black. The color well opens the Mac's color picker. The screen shows each color right away, and it's saved once the picker is closed, or else with the dialog. The color well shows your selection even when the screen shows artwork.
  - **Firmware** shows whether the sidebox runs the firmware in the app, or that it isn't connected. If they differ, there's a button to update it. Sidebox also asks once each time it's open, when its own helper connects. During the update the row and the window's status show progress, and the Helper row is hidden.
  - **Helper:** if it's stopped, click Start. If you're using a checkout's helper, this shows its path and a button to use Sidebox's again. Otherwise it's hidden. Switching helpers doesn't change the layout.
  - **Spotify account:** for liking songs. It's the same for every player, so it's here and not in the player's settings. **Connect…** opens a sheet in place of Settings, which walks you through making your own Spotify app (~2 minutes), then opens Spotify's login. Once that sheet closes, Settings is back. The account isn't in the layout, so undo and Reset leave it alone.
    - The player's **Show like button** is grayed out until it's connected, and says to connect it here, with a link. The player only shows its heart with both.
    - It needs Spotify Premium.
    - The login expires after 180 days. Then the row says so, and **Reconnect…** logs in again with the same app. If you deleted that app, **Create a new one** in the sheet shows all the steps again.
    - **Disconnect** only deletes the login on this Mac. To take away Sidebox's access, click Remove access in [Manage apps](https://www.spotify.com/account/apps/).
  - **Default layout:** at the very end. **Reset** goes back to the default layout, which has one page. Widgets that aren't in that one are taken off the screen, also if it has another one of their kind. The sidebox's own settings and those of the other widgets stay. Undo brings everything back. **Edit → Reset to Default Layout** does the same. It has no shortcut, so that it doesn't happen by accident. While there's a [mistake in the file](#how-the-editor-handles-manual-changes), only the menu item works.

## Editing the layout by hand

Sidebox creates `layout.json` the first time you change the layout. If you're still using the [default layout](../host/sidebox_host/default_layout.json), move a widget and choose **Edit → Undo** to save a copy.

In Finder, press Shift-Command-G, enter `~/Library/Application Support/sidebox` and press Return. Open `layout.json` in a text editor. The board updates whenever you save it.

- `x` and `y` give a widget's top left corner in pixels on the 720×720 screen. Keep `w` and `h` as they are. Each widget has one size.
- Add `"page": 1` to a widget to put it on the second page, `"page": 2` for the third, and so on. Swipe sideways on the sidebox to get there. Widgets without a `page` are on the first one.
- Leave a widget out to hide it. See [its folder](../widgets/) for the settings it accepts.
- Set `"rotation": 90` alongside `"widgets"` to turn the picture clockwise for a cable at the top. Use `0` for the right, `180` for the left or `270` for the bottom.
- Set `"show_fps": true` at the same level to show the FPS counter. It counts only frames where something changed.
- Set `"background": {"artwork": false, "color": "#203348"}` at the same level for a dark blue screen with the cover on the player alone.

If the JSON is invalid or widgets overlap or go off the screen, the board keeps the last good layout. Open Sidebox to see what's wrong or [check the helper log](../docs/troubleshooting.md#open-the-helper-log). Move the file out of the folder to go back to the default.

See [an example with the widgets rearranged](../sim/layouts/flipped.json) and the [layout format](../docs/protocol.md#layout).

### How the editor handles manual changes

- Opening the page never changes the file. A layout that isn't on the grid is shown as it is. The first move puts everything on the grid.
- Several widgets of a kind are told apart by their [`name`](../docs/protocol.md#layout) in the file, and each has its own place and settings. The page gives a new one a name only if it needs one: the first that no other widget has, out of `github-2`, `github-3`, ... It never changes the names of the others.
- The library has one row for all widgets of a kind. Delete on a row takes off the one that's selected, or else the first one in the file that's on the page you see.
- A setting that isn't in its menu is shown as it is in the file, e.g. the id of a Slack workspace that you left. It stays until you choose another one.
- Fields that the page doesn't know stay in the file.
- A widget that the page doesn't know is a box with its name. You can move, remove or replace it like any other widget. It isn't in the library, so use Undo to bring it back.
- If an image of your own isn't in its folder, the widget looks like it would without one.
- What's on the screen is what's in the layout, so nothing about the library is saved. The settings of a widget are gone once it's off the screen, unless you undo. So are fields that were added to it by hand.
- If the file changes while the page is open, the page shows the new layout and undo starts over. A command that's clicked while it reads the file is for the new layout.
- While there's a mistake in the file, nothing can be moved, since saving would overwrite it. **Edit → Reset to Default Layout** starts over: it replaces the file, and Undo can't bring the one with the mistake back.

## Two apps

The editor is a page that only works in the Mac app. To see it without building the app, [take a screenshot](#screenshots). The page needs no build step or server. It uses the widgets' [design](../design/README.md), so keep this folder next to `design/` and `widgets/`.

Run `configurator/mac/build.sh` from the root of the repo to build Sidebox in `~/Applications`. Add `dev` to build Sidebox Dev. You can install both at the same time.

| | **Sidebox** | **Sidebox Dev** |
|---|---|---|
| For | Every day | Working on the page |
| Build it with | `configurator/mac/build.sh` | `configurator/mac/build.sh dev` |
| The page | Packed inside, so it doesn't need the repo | Read from the checkout that it was built in |
| Helper | Installed when a board is set up, and updated on launch | No installation. Shows the same status and controls as Sidebox |
| Firmware | Built and packed with the app | None |
| After a change to the page | Build it again | Press Cmd-R |
| Layout file | `layout.json`, the real one | `layout-dev.json`, next to it. The helper doesn't read that one, so the board stays as it is |
| Extras | | "Inspect Element" in the context menu. Cmd-click the window's title to see where the layout file is |

- The About window shows the commit that the app was built from.
- A change to the Swift code needs a new build for both.
- To use another layout file: `open -a "Sidebox Dev" --args -layout FILE` (quit it first, if it's open).
- Building needs Apple's developer tools (`xcode-select --install`), and [uv](https://docs.astral.sh/uv/) and [ESP-IDF](../README.md#1-install-the-tools) for Sidebox. Sidebox runs on its own. Sidebox Dev needs the developer tools at runtime too.

## Files

- **`index.html`, `style.css`:** the page.
- **`look.js`:** gives the page the colors of the Mac, and makes room for the title bar. The page is the background of the whole window, so it also draws both sidebars.
- **`editor.js`:** what the user does (dragging, keyboard, the app's commands), and showing the screen.
- **`library.js`:** the sidebar with all the widgets.
- **`settings.js`:** the sidebar with the settings of the widget that was clicked, or else of the page.
- **`pages.js`:** the row of pages below the screen, and what happens to the layout when they change.
- **`swipe.js`:** moving to another page, with a swipe of two fingers over the screen or a click.
- **`preferences.js`:** the dialog with the settings of the sidebox itself. It's called that in all of the code, to tell the two apart.
- **`account.js`:** the Spotify account in Settings, and the sheet that connects it.
- **`setup.js`:** the sheet that sets up a new board, or installs the firmware again.
- **`background.js`:** what's behind the widgets: its part of that dialog and the preview on the screen.
- **`widgets.js`:** the widgets in a layout: telling them apart, what's set, and how to show one. Which ones there are is in `design/list.js`, and their names and settings are in each one's [`design.js`](../design/README.md#adding-a-widget).
- **`images.js`:** your own images: making them small, and showing them.
- **`store.js`:** the layout: changing it, undo, and keeping it in step with the file. It doesn't know that there is a page.
- **`room.js`:** where a widget lands, and where the others go. The grid is only in here: everything else works with the layout in board pixels, as in [`docs/protocol.md`](../docs/protocol.md#layout).
- **`mac/`:** the app, in Swift.
  - `App.swift` starts it, and has the menu bar.
  - `pack.py` puts the helper and Python in Sidebox and writes the agent's plist.
  - `licenses.py` collects the licenses of what others made, for `THIRD_PARTY_LICENSES.txt` in Sidebox's `Contents/Resources`. The firmware's come from the source files that were linked into it, so a new component is in there by itself. If something has no license, the build stops and says what. `licenses/` has the texts that the bundled Python and some of its packages leave out.
  - `Helper.swift` installs, updates and uninstalls the agent. `Job.h` asks launchd which jobs are loaded.
  - `EditorWindow.swift` is the window, with the status under its title.
  - `TitleBar.swift` moves the window, where the page is under the title bar. It also keeps the title and the toolbar between the sidebars.
  - `Look.swift` is what the page has to know about the window to look like a part of it: colors and sizes.
  - `Commands.swift` has the toolbar, the Edit menu, and the page's commands for the app's menu.
  - `Editor.swift` shows the page and connects it to the Mac.
  - `LayoutFile.swift` reads and saves the layout file.
  - `Images.swift` keeps your own images.
  - `Connection.swift` knows if the sidebox is connected and which firmware it's running.
  - `Firmware.swift` compares it to the one in the app and runs the updater and the flasher.
  - `Setup.swift` lists the boards that are plugged in, and keeps track of setting one up.
  - `Spotify.swift` logs in to Spotify, and keeps the account for the helper.
- **`tests/`:** the [tests](#tests), except for the ones about one widget's settings, and `screenshot.py`. Both show the page with the fake Mac in `fake_mac.py`.

## The connection to the Mac

Whatever shows the page gives it an object, `window.sidebox`, before its scripts run. Without one, the page only says that it needs the app.

| | |
|---|---|
| `get()` | Returns a promise for `{ layout, defaultLayout, choices, connected, helper, firmware, accounts, setup }` |
| `updateFirmware()` | Updates the board with the firmware in the app. The app shows any error. Returns a promise that resolves when done |
| `installFirmware(port)` | Puts the firmware in the app on the board at that port, whatever is on it. Returns a promise that resolves when done. `setup` says how it goes |
| `openLoginItems()` | Opens Login Items in System Settings |
| `startHelper()` | Starts Sidebox's helper, replacing a checkout's if needed. The app shows any error. Returns a promise that resolves when done |
| `save(layout)` | Returns a promise that resolves once the layout is in the file. If that didn't work, it rejects with an `Error` whose message says why, for the user |
| `saveImage(png)` | Keeps an image, a PNG as base64. Returns a promise for its name, which goes into the settings. If that didn't work, it rejects like `save()` |
| `image(name)` | Returns a promise for the image with that name, as base64, or `null` if there's none |
| `connectSpotify(clientId)` | Opens Spotify's login, for the user's own Spotify app. Returns a promise that resolves once the account is kept. If that didn't work, it rejects like `save()`, with what to do about it |
| `disconnectSpotify()` | Forgets the account. Returns a promise that resolves when done |
| `open(url)` | Opens a web page in the default browser |
| `look` | How the window around the page looks: `{ titleBar, left, right, active, colors }` |
| `onlook()` | Set by the page. Call it after `look` was replaced by another one |
| `show({ status, commands })` | Called by the page, to have something shown around it. Often with the same things as before |
| `onchange()` | Set by the page. Call it when any of what `get()` returns may be different now: the file was edited, there are other choices, an account expired, or the sidebox was plugged in or out, or a helper started or stopped. The page then calls `get()` again |
| `onscroll({ phase, x, y, dx, dy, time })` | Set by the page. Call it for everything that's scrolled anywhere on the page, except for what the Mac adds after the fingers are lifted |
| `oncommand(name)` | Set by the page. Call it to run one of the commands |

- `layout` and `defaultLayout` are what's in the layout file and in `default_layout.json`: the whole object, not only its `widgets`. Without a file, `layout` is the default one.
- `choices` is what the menus in the settings offer, by the widget's `type` and the name of the setting: `{"slack": {"workspace": [{"value": "T0123ABCD", "label": "My lab"}]}}`. `value` is what goes into the settings, and `label` is what the user sees. Some have more, e.g. a Slack workspace can have its `icon`, as a URL. `choices` is `{}` if there are none.
- `connected` is whether the helper is connected to the sidebox. Changes don't show up there otherwise.
- `helper` is `{ kind: "sidebox" }`, `{ kind: "dev", checkout: "/path/to/repo" }` or `{ kind: "stopped" }`. A helper running in a terminal can have `connected` true while the background one is stopped.
- `accounts` are the ones that the app keeps for the helper, by name: `{ spotify: { name, clientId, expired } }`. `name` is what Spotify shows, and `expired` is true once you have to log in again. One that isn't connected isn't in it.
- `firmware` is `{ available: true, board, app }` if there's an update, `{ available: false, board, app }` if it's up to date, or e.g. `{ progress: "Sending firmware (42%)" }` during the update. `board` and `app` are the hashes of the firmware on the board and in the app. `board` is missing for firmware from before the hashes. It's only `{ app }` while the board hasn't said which firmware it runs, e.g. when it isn't connected, and `null` in Sidebox Dev.
- `setup` is about [setting up a new board](#setting-up-a-new-board): `{ first, installed, boards, sidebox, helperOff }`. It's `null` in Sidebox Dev, which has no firmware.
  - `first` is whether no sidebox has ever connected to this Mac. The page then opens the sheet by itself.
  - `installed` is whether the firmware was installed, but the board hasn't connected since.
  - `boards` are the ports with the USB chip of **USB TO UART**, and `sidebox` is whether there's one with Sidebox's firmware in **USB OTG**.
  - `helperOff` is whether the helper is turned off in System Settings.
  - During an installation it also has `installing: { percent }`, which is `null` while the board is checked. After one that failed, it has `failure: { port, reason, found, error, details }`. `reason` and `found` are from `host/sidebox_host/flash.py`, and `details` is the log.
- `titleBar` is how much of the page's top is under the title bar, in CSS pixels. It can change, e.g. in fullscreen. Clicks there are for the window, so the page has nothing to click in it.
- `left` and `right` are how wide the two sidebars are. The title and the toolbar are between them. `left` includes the gap around the left sidebar.
- `active` is whether the window is the one in front. macOS dims its own parts of the others, and the page does the same with the sidebars.
- `colors` are `window` (the background), `separator`, `accent`, `sidebar` and `sidebarInactive`, for when the window isn't `active`. Each is a CSS color for both light and dark mode: `"light-dark(rgb(255 255 255 / 1.0), rgb(30 30 30 / 1.0))"`. The page can't get these by itself: WebKit's own accent color is always the same blue.
- For `onscroll()`, `phase` is `"start"`, `"move"`, `"end"` or `"cancel"` for fingers on a trackpad, and `"wheel"` for a mouse wheel. `x` and `y` are where the pointer is, and `dx` and `dy` how far it went, like in the browser's own events (CSS pixels). `time` is in ms, from any start. The page doesn't use the browser's events for swipes: they don't say when the fingers are lifted, and a separate call for that could overtake them while the page is busy.
- `status` is a word or two on how things are, for the user: `"Connected"`. Screen readers should say it when it changes.
- `commands` are the names of the ones that are possible right now, out of `preferences`, `install` (the firmware, over UART), `undo` and `reset`. So `["preferences", "install"]` means that there's nothing to undo or to reset. The page ignores a command that isn't possible.
- If there's a mistake in the file, `get()` returns `{ error, defaultLayout, choices, connected, helper, firmware, accounts, setup }` instead, where `error` says what's wrong with it. The page expects every `layout` to follow the rules that the helper has for it (`check()` in `host/sidebox_host/layout_file.py`).
- Calling `onchange()` too often is fine, also after a `save()` from the page itself. The page never has more than one call waiting for an answer.

In the app, `Editor.swift` makes this object. Layouts go through it as text: WebKit turns the numbers of an object into floats and forgets the order of its fields, and the helper only takes whole numbers.

**What macOS doesn't tell:** there's no way to ask for the shape of a sidebar (the gap around it, its corners, its edge and its shadow), so those are copied from macOS 26. They are at the top of `style.css`. The width of the window's buttons isn't copied: the app measures where they end.

**Increase Contrast** makes the colors in `look` stronger. The page adds clear edges, which it finds out about with `prefers-contrast`. Nothing has to be done for Reduce Transparency: the page is never see-through.

**Cmd-Z** is only in the app's menu. The page sees the keys first if it has the focus, so it must not undo by itself: that would be twice. While the panel to choose an image is in front, the Edit menu does nothing. Cut, Copy, Paste and Select All are in the Edit menu too, for the text fields in the page: without them, their keys don't get there.

**The layout file:** the app reads and saves it with the helper's own code, `host/sidebox_host/layout_file.py`, so the rules for it are only in one place. Sidebox runs that with its own Python. Sidebox Dev runs it with `/usr/bin/python3` (3.9), so that file can't use anything newer or any packages. Saving replaces the file in one go, since the helper reads it 10 times a second.

**Images:** the page makes an image 256px wide or tall, and the app saves it in `images/`, next to the layout file. It's named after its contents, and is never changed or deleted: undo and a copied widget can still need it, and they are ~100KB at most. The helper makes it the right size for the board (`widgets/slack/icons.py`).

**`choices`:** the helper writes them to `choices.json`, next to the layout file, whenever they change (`host/sidebox_host/choices.py`). The app only reads that file. Without one, or if it can't be read, there are no choices.

**Accounts:** some widgets need an account, which only the app can log in to, since that needs a window. The app keeps it for the helper in a file next to the layout file, which only you can read (`0600`). For Spotify, that's `spotify.json`:

```json
{"client_id": "…", "refresh_token": "…", "name": "Display Name", "connected_at": 1766000000, "expired": false}
```

- The app writes all of it when you connect or reconnect, and deletes it when you disconnect. Nothing else.
- The helper keeps the access tokens in memory. When Spotify sends a new `refresh_token`, the helper saves it, since the old one stops working. When Spotify doesn't take it anymore (`invalid_grant`: 180 days are over, or you removed the access on Spotify's site; `invalid_client`: you deleted your Spotify app), the helper leaves it out and sets `expired` to `true`. Then Settings says so.
- The app also counts the 180 from `connected_at` itself, since the helper only notices when it asks Spotify: not while it's stopped or nothing plays.
- Both replace the file in one go.

The app logs in with `ASWebAuthenticationSession` and PKCE, so there's no secret: only the Client ID of your own Spotify app, which has `sidebox://spotify` as its Redirect URI. It asks for `user-library-read` and `user-library-modify`, and `GET /me` for the name. Spotify has no way to take back a login, so the sheet says where to do that.

**Changes from outside:** the app looks at the layout file's date, `choices.json` and `spotify.json` twice a second.

**`connected`:** the helper holds a lock on `connected.lock`, next to the layout file, for as long as it's connected to the sidebox. macOS releases it when the helper exits, also after a crash, so it's always right. The helper empties the file before taking the lock. When the board answers [`firmware.status`](../docs/protocol.md#firmware-updates), the helper writes the hash into it, or `-` for a reply without one. The app only reads it while locked.

**Firmware updates** run in a separate process with the app's Python (`sidebox_host.update --json`). The updater sends one line per step and stops the helper until it's done. Quitting waits for it. The firmware image and its hash are in `Resources/firmware/`, outside the files that decide whether to restart the helper.

## Setting up a new board

If no sidebox has ever connected to this Mac, Sidebox opens with a sheet that walks you from plugging in the board to seeing the widgets on it. The app says what's plugged in and how the installation goes, and `setup.js` works out the step from that.

- **Has one ever connected?** The helper leaves the last board's hash in `connected.lock`. So if there's something in it, the answer is yes.
- **Which board?** The app asks macOS for the USB devices, and never opens a port: that would restart the board. The USB chip on the board is a common one, so with more than one of them, Install is off. It installs only on the device that was shown.
- **A board that has Sidebox already** shows up over USB OTG with its name. Then there's nothing to install, and the sheet goes on to connecting.
- **The installation** runs `sidebox_host.flash --json --port …` with the app's Python. Quitting waits for it. If you leave before moving the cable to USB OTG, the sheet continues there the next time.
- **The helper** isn't installed until there's a board with Sidebox's firmware: macOS tells you about new background items, and that would be too early. If it's turned off in System Settings, the sheet says so.
- **It's done** once the board has told the helper which firmware it runs.
- **Install or Reinstall Firmware…** in the app's menu opens the same sheet, also when nothing is connected, e.g. for a frozen board or another one. If Settings is open, that closes. A board that has Sidebox already doesn't skip anything then: what's connected only counts once the installation is done.

To try it on a Mac that already had one, open Sidebox like this. It only ignores that there was one. The layout and the helper are the real ones.

```bash
open ~/Applications/Sidebox.app --args -firstLaunch YES
```

## The login item

Sidebox's agent (`local.sidebox.host`) runs the bundled Python. `pack.py` includes the packages from `host/uv.lock` and hashes the files the helper gets, including local changes. That hash is the last argument in the agent's plist. The running job still has the old argument after you replace the app. When they differ, Sidebox unregisters the agent and registers it again. Changing only the page or Swift code leaves the helper running.

`SMAppService` knows whether the agent is registered. Both apps also ask launchd once a second, off the main thread, which job is loaded. A registered agent can be stopped for this login with `launchctl bootout`. Opening Sidebox then leaves it stopped. The same goes while `local.sidebox.host.dev` is loaded. Its arguments say which checkout it uses.

`host/login-item.sh start` runs Sidebox's executable with `--start-helper`. Only the app can register a plist with a bundle-relative program. A fresh registration picks up a new build even after a stop. The app doesn't open a window for this.

## Making room

The grid has 10x10 cells of 42px, with 28px between them and 24px around them. The widgets are made to fit it exactly. They only start at every second column, so that they line up.

The widget you drop is fixed, and `room.js` looks for the cheapest way to place the others. Moving a widget costs something, and more the further it goes. So does every row that something starts in, which keeps things lined up. The widget may also land next to where you dropped it, if that's a lot tidier. The numbers are at the top of the file. This takes ~1ms for the default layout. Many round buttons have many more ways to fit, so with ~20 of them it takes ~0.1s while dragging, and ~0.4s to add one with Enter.

## Screenshots

`screenshot.py` takes a picture of the page without the app, in ~4 seconds. Run it from the top of the repo:

```bash
configurator/tests/screenshot.py out.png
configurator/tests/screenshot.py out.png --dark --select github              # with its settings
configurator/tests/screenshot.py out.png --layout sim/layouts/flipped.json   # any layout file
configurator/tests/screenshot.py out.png --layout sim/layouts/pages.json --page 2
configurator/tests/screenshot.py out.png --scene not_saved
configurator/tests/screenshot.py out.png --scene spotify_sheet
```

- `--page`: the page to show, counted from 1.
- `--select`: the widget to click, by its [`name`](../docs/protocol.md#layout) in the layout: `github`, `macro-mic`, `slack-2`, ...
- `--scene`: `not_connected`, `not_saved` (saving failed), `behind` (another window is in front), `preferences` (the sidebox's own settings are open), `dev_helper` or `helper_stopped` (the same dialog with the helper in it), `firmware_current`, `firmware_available`, `firmware_updating`, `mistake` (somebody made one in the layout file while the page was open), `spotify_account` or `spotify_account_expired` (for the settings that need it, with `--select player`), `spotify_connected` or `spotify_expired` (the account in the same dialog), `spotify_sheet`, `spotify_error` or `spotify_reconnect` (the sheet that connects it, opened from there), or `setup`, `setup_found`, `setup_installing`, `setup_no_answer`, `setup_move` or `setup_done` (setting up a new board), or `setup_reinstall` (the same sheet, opened from the app's menu). If the file for `--layout` has a mistake, the picture shows what the page says when it's opened with that.

The picture is as big as a new window of the app. What the app puts over the page isn't in it, so there's empty room at the top: for the window's buttons, the title with the status, and the toolbar. The colors are the ones that macOS has by default. The time is always 3:34, like in the simulator. One pixel of the sidebox's screen is one pixel in the picture, so it can be held against a screenshot from there.

Like the tests, it needs Playwright's WebKit, and downloads it the first time (~300MB of disk).

## Tests

`tools/check.sh` runs all of them side by side, in ~25 seconds:

```bash
osascript -l JavaScript configurator/tests/room.js   # making room
uv run --project host --group browser pytest configurator/tests   # the page
configurator/tests/mac.sh   # the Mac app
```

The ones for the page include each widget's own (`widgets/*/test_editor.py`). To run only those of one widget, add e.g. `-k slack`.

The second one needs Playwright's WebKit, which `tools/check.sh` downloads the first time (~300MB of disk). To run them in Chrome instead, leave out the settings in `pytest.ini`: `pytest -o addopts= --browser chromium --browser-channel chrome configurator/tests`.

`mac.sh` also imports the providers and updater with the bundled Python in an empty environment and checks the app's signature afterwards. It never opens Sidebox or registers an agent.

The tests for the Mac app are in `configurator/tests/mac.swift`. They use the app's own window, with a temporary layout file. It's open, but invisible, and the mouse goes through it. They also click the buttons in the toolbar, press Cmd-Z, and press the mouse button in the title bar. Those clicks are only made up inside the test, so they don't move the mouse.
