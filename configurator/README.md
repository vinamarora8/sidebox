# Configurator

A page to move the widgets around on the sidebox. For now it runs in a browser, with sample data. The Mac window that shows it and saves to the real layout file comes with [#47](https://github.com/vinamarora8/sidebox/issues/47).

```bash
open configurator/index.html
```

There is no build step and no server. The widgets are the ones from [`design/`](../design/README.md), so the two folders have to stay next to each other.

## What it does

- Drag a widget, and the others move out of the way. A dashed outline shows where it will land. Let go off the screen, or press Esc, and nothing changes.
- Tab goes from widget to widget, and the arrow keys move the one with the focus. Cmd-Z undoes.
- Every change is saved right away. If that fails, the page says so and keeps the change. "Try again" or the next change saves it.
- **Reset** goes back to the default layout. This is also how a hidden widget of that layout comes back, until there is a library ([#50](https://github.com/vinamarora8/sidebox/issues/50)).

The layout file can also be edited by hand, so a few things are about not getting in the way of that:

- Opening the page never changes the file. A layout that isn't on the grid is shown as it is. The first move puts everything on the grid.
- Fields that the page doesn't know stay in the file. A widget that it doesn't know is a box with its name, and can be moved like the others.
- Only Reset removes widgets: the ones that aren't in the default layout (e.g. the lock button), since that one fills the screen. Undo brings them back.
- If the file changes while the page is open, the page shows the new layout and undo starts over.
- While there's a mistake in the file, nothing can be moved, since saving would overwrite it. Only Reset does that.

## Files

- **`index.html`, `style.css`, `editor.js`:** the page.
- **`room.js`:** where a widget lands, and where the others go. The grid is only in here: everything else works with the layout in board pixels, as in [`docs/protocol.md`](../docs/protocol.md#layout).
- **`sample.js`:** stands in for the Mac.

## The connection to the Mac

Whatever shows the page gives it an object, `window.sidebox`, before its scripts run. Without one, `sample.js` makes one up.

| | |
|---|---|
| `get()` | Returns a promise for `{ layout, defaultLayout, connected }` |
| `save(layout)` | Returns a promise that resolves once the layout is in the file. If that didn't work, it rejects with an `Error` whose message says why, for the user |
| `onchange()` | Set by the page. Call it when any of what `get()` returns may be different now: the file was edited, or the sidebox was plugged in or out. The page then calls `get()` again |

- `layout` and `defaultLayout` are what's in the layout file and in `default_layout.json`: the whole object, not only its `widgets`. Without a file, `layout` is the default one.
- `connected` is whether the sidebox is plugged in.
- If there's a mistake in the file, `get()` returns `{ error, defaultLayout, connected }` instead, where `error` says what's wrong with it. The page expects every `layout` to follow the rules that the helper has for it (`check()` in `host/sidebox_host/providers/layout.py`).
- Calling `onchange()` too often is fine, also after a `save()` from the page itself. The page never has more than one call waiting for an answer.

In a WebKit window this can be a script that runs at document start, with two message handlers that reply (`WKScriptMessageHandlerWithReply`):

```js
window.sidebox = {
  get: () => webkit.messageHandlers.get.postMessage(null).then(JSON.parse),
  save: (layout) => webkit.messageHandlers.save.postMessage(JSON.stringify(layout)),
};
```

**Important:** send the layout as text, as above. WebKit turns the numbers of an object into floats and forgets the order of its fields, and the helper only takes whole numbers.

The window also has to let the page read `design/`: give `loadFileURL:allowingReadAccessToURL:` the folder that has both.

## Making room

The grid has 10x10 cells of 42px, with 28px between them and 24px around them. All of today's widgets fit it exactly. They only start at every second column, so that they line up.

The widget you drop is fixed, and `room.js` looks for the cheapest way to place the others. Moving a widget costs something, and more the further it goes. So does every row that something starts in, which keeps things lined up. The widget may also land next to where you dropped it, if that's a lot tidier. The numbers are at the top of the file. This takes ~1ms for a full screen.

## Tests

`tools/check.sh` runs both, in ~10 seconds:

```bash
osascript -l JavaScript configurator/tests/room.js   # making room
uv run --project host --group browser pytest -n 4 --browser webkit configurator/tests   # the page
```

The second one needs Playwright's WebKit, which `tools/check.sh` downloads the first time (~300MB of disk). `--browser chromium --browser-channel chrome` runs them in Chrome instead.
