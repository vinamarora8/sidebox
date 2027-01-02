# Design

The sidebox's widgets as a working web page. It's the source of truth for how the UI looks and moves. The board's code follows it, not the other way around.

The design is three things:

- **What the widgets share:** the grid, colors, type, buttons and motion, in `theme.css` and `theme.js`.
- **Pages of widgets:** how to swipe between them, in `pages.js` and `theme.css`.
- **Each widget:** its script and stylesheet, `design.js` and `design.css` in its folder in [`widgets/`](../widgets/README.md).

A widget's script also has what the [editor](../configurator/README.md) says about it: its name, what it does in a few words, and its settings. That isn't about how it looks, but this way everything that the two pages need to know about a widget is in one place.

Where the widgets go on the screen is *not* design. It's data, in a layout file that the user changes with the [Mac app](../configurator/README.md). The default layout (`host/sidebox_host/default_layout.json`) is only a place to start from.

## Viewing

```bash
open design/index.html                      # one of each widget
configurator/tests/screenshot.py out.png    # a whole screen: the editor, with the default layout
```

Open the catalog for how a widget behaves and which states it has. Take a screenshot of the [editor](../configurator/README.md#screenshots) for how it looks among the others, on the grid and with its settings.

There is no build step and no server. The first page of the catalog has one of each widget, also the ones that aren't in the default layout. They run on made-up sample data and the real time, and all of them can be touched. The bottom of the page lists the actions the board would send.

A widget's other states (muted, nothing playing, ...) are in its own view. To open it, click the name under the widget, or put it in the address: `index.html#player`. It's the name of the widget's folder. Touches change states there too, so after one a label can be wrong. A reload puts everything back.

The last one on the first page is **Pages** (`index.html#pages`): a whole screen, with a few pages to swipe between.

## Files

- **`theme.css`, `theme.js`:** what the widgets share: the tokens (grid, color, type), buttons, badges, tiles, and how a widget is made. Also the screen and its backdrop. Every length is in board pixels.
- **`list.js`:** the list of widgets, by the names of their folders. The catalog and the editor load their files from it, and show them in its order.
- **`pages.js`:** swiping between pages, and the dots that show which one it is.
- **`index.html`, `app.js`:** the catalog, with the list of actions at the bottom.
- **`fonts/`:** Inter Display, used for all text, Bebas Neue, used for the clock digits, and Font Awesome 5, which most of the board's icons are made from (the page has them as inline SVGs). Each comes with its license (SIL OFL 1.1).

In a widget's folder:

- **`design.js`:** what is in the widget, its sample data, all its states (`CATALOG`), what each touch does, and which action it sends to the Mac. It also has the widget's name and settings in the editor (`EDITOR`).
- **`design.css`:** its layout, look and motion.

## Adding a widget

1. Make a folder for it in `widgets/`, with a `design.js` and a `design.css`. The script adds the widget to `WIDGETS`, its states to `CATALOG`, and its name and settings to `EDITOR`. The comments in `theme.js` say what goes into them.
2. Add the folder's name to `list.js`, next to related widgets.

Then it's in the catalog and in the editor's library. The outline around it in the editor is as round as the first thing in it with round corners. What else a widget needs is in [`widgets/README.md`](../widgets/README.md#adding-a-widget).

## Using a widget somewhere else

A widget is one element with its own size, and everything in it is placed from its top left corner. It works on any page that loads the same stylesheets and scripts as `index.html`, except `app.js`:

```js
const { element } = createWidget('macro', { id: 'mic' });
element.inert = true; // only show it: touches go to what's around it
somewhere.append(element);
```

There can be any number of the same widget, each with its own state. The comment above `createWidget()` in `theme.js` has the other options. The editor in [`configurator/`](../configurator/README.md) shows its widgets this way.

## Rules

1. **Design first.** A change to how the UI looks or moves starts here, and lands in the same PR as the change to the board's code that implements it.
2. **Copy the numbers.** Positions, sizes, colors, durations and curves are all written out in the stylesheets, and touch thresholds in the scripts. Take them from there; don't measure a screenshot or eyeball it. This README points to them instead of repeating them, so there is only one copy to keep right.
3. **Never let the two drift.** If the board can't do what the design says (too slow, no such font, ...), change the design here with the user's OK. Don't quietly do something else in `widget.c` or `ui/`.
4. **Keep it plain.** No framework, no build step, sample data only. It must keep opening with a double click.
5. **No options.** There is one design for each widget: no switches, variants or alternative modes. A state that a widget can be in (muted, nothing playing, ...) is not an option: it goes into the widget's own view. The settings in the editor only change which state a widget shows.
6. **Every state can be looked at.** A state that a widget's script can show is in its `CATALOG`, also if a touch gets there. The first one is its normal state, which is the one on the first page. The board shouldn't have looks that can't be seen here.
7. **No shadows on widgets.** To set something apart, leave a gap around it.

## Reading the design

**Grid.** Three numbers decide how big widgets are and how far apart: the screen margin, the gutter and the tile padding. They set up five equal columns, and every widget spans one or more of them. All of this is defined at the top of the "Tokens" section in `theme.css`, and the file's header comment says how big a board pixel is. How big a widget is and what's inside it is in the "Layout" section of its stylesheet. Where it can go is up to the editor, which splits every column in two ("Making room" in [`configurator/README.md`](../configurator/README.md#making-room)).

**Type.** On the board every size and weight is its own bitmap font, so the design uses only four. They are listed with the type tokens in `theme.css`.

**Fonts on the board.** `tools/make-fonts.py` converts the four fonts for LVGL. The builds run it on their own, and keep the result in their own folders.

- Text is Inter Display, which is close to San Francisco, the Mac's system font. Apple licenses that one for Apple platforms only, so it can't be in the repo or on the board.
- `fonts/InterDisplay.ttf` isn't the original: `tools/make-inter.py` makes it from [Inter](https://rsms.me/inter/). It leaves out what the board can't do, so that the browser doesn't do it either (arrows for `->`, characters that aren't ASCII, ...).
- What the browser does with it on its own is baked into the board's fonts: digits of equal width, and the raised colon in times (20px only).
- The title's `letter-spacing` is not baked in: it is part of its text style in `ui/theme.c`. LVGL only takes whole pixels.
- `sim/build/sidebox-sim --scene fonts` shows the four text fonts, to compare with a browser. Text in the browser looks a little heavier, because macOS thickens it when it draws it.

**Touch.** The widgets' scripts are the reference for behavior, with the buttons in `theme.js`. Two things are the same everywhere:

- A button acts when the finger lifts, and only if it is still on the button (or within `SLOP_PX` of it). Dragging off cancels, dragging back presses it again.
- What has an on and an off flips at once, without waiting for the Mac, e.g. play/pause.

A sideways swipe anywhere goes to another page, if there is one. A button that it starts on isn't pressed. Only what's dragged itself keeps its swipes: the player's art (if it's turned on in its settings) and seek bar, and the volume rail. Those have `data-own-drags` in their scripts, and `UI_FLAG_OWN_DRAGS` on the board.

**Panels.** A widget can open a panel over the others while someone uses it, e.g. for controls that need more room. How it looks and moves is part of the widget's design, like everything else in it. `.panel` in `theme.css` has the usual background. The rest works the same for every widget: the panel is centered on it as far as the screen margin allows, a touch around it only closes it, and so do 10 seconds without a touch. See [Opening a panel](../widgets/README.md#opening-a-panel). On the page, `panelTop()` and `catchTouchesAround()` in `theme.js` are for the first two.

Some widgets have more that's easy to miss, e.g. the volume rail is a *relative* drag. The comments in their scripts say so.

**Icons on the board.** They come from two places, and the builds convert both on their own.

- Most are Font Awesome glyphs. `tools/make-fonts.py` puts them in small fonts, one per size, with only the ones that the board uses. Each widget's code names its own, by size and codepoint ([how](../widgets/README.md#an-icon-from-font-awesome)). The pixels are the same as in LVGL's built-in fonts.
- Others are drawn for a widget, e.g. the speaker in `widgets/volume/design.js`. Every part of one has a `data-board-image` with its name on the board, and `tools/make-images.py` converts them into `ui/images/`. See [Drawn icons](../widgets/README.md#drawn-icons).

An image that the Mac sends is neither, e.g. a workspace's icon on a Slack button. The widget's Python code makes it (`widgets/slack/icons.py`), with the numbers from the stylesheet, so a change there has to be copied over.

**Backdrop.** The board can't blur, so the Mac sends a finished full-screen image: blurred, darkened, and dithered for the 16-bit panel. `host/sidebox_host/backdrop.py` renders it with the numbers of `.backdrop` in `theme.css`, so a change there has to be copied over. The art is the player's, and only there while a player is on the screen (`artwork` in its `EDITOR`, which the editor shows too). Without a player, with artwork turned off in the player's settings, or with nothing loaded in Spotify, the screen shows the color picked in Settings (`--screen-color`, default `#07080b`). The chosen color never tints the edges of the blurred art. In the catalog, every widget has a piece of it, at its real size, as if there were a player. The simulator shows the same image for these three tracks.

## Motion

Durations and curves are in the "Motion" section at the end of each stylesheet: buttons in `theme.css`, everything else with its widget.

_Rule of thumb:_ things move only when touched or when something really changed. Nothing loops.

Big images never move or scale, because the board is too slow for that (it takes ~14ms just to redraw a 240px image). Pages are the exception: the board only moves pictures of them, which it can do at the ~59 frames per second of its display. It moves them by at most 96px per frame, because it draws the next page just before it comes in. So a landing that has more than half a page to go starts a bit slower than here. Nothing on them changes until the page has landed. On a track change the title and artist slide in, the new art fades in quickly, and the backdrop cuts. While paused, the art only dims.

The motion is deliberately plain for now. Richer versions were tried (the art sliding in, shrinking while paused, the backdrop cross-fading) and set aside until the basics run on the board.

## History

The layout was picked from six boards (A to F) explored on a [design canvas](https://claude.ai/artifact/61F7YRDFU6WmnDSChpKuy4), which is private to the owner. `design/` started as board F on 2026-12-14. From then on, changes are made in the repo.

On 2026-12-15 the transport moved next to the art, which freed the bottom row for macros. The rail and the buttons got bigger. Later that day GitHub notifications took the place of the lock button, which is still there as a widget.

Until then, the page was one screen with the default layout. Since the editor, the screen is whatever the user makes of it, so on the same day the page became a catalog of the widgets.
