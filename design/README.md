# Design

The sidebox screen as a working web page. This directory is the source of truth for how the UI looks, where things sit and how they move. The code in `ui/` follows it, not the other way around.

## Viewing

```bash
open design/index.html
```

There is no build step and no server. The page runs on sample data: three made-up tracks, made-up Claude usage, and the real time. Under the screen it lists the actions the board would send for each touch.

## Files

- **`index.html`:** what is on the screen, block by block.
- **`style.css`:** the tokens (grid, color, type), then layout, look and motion. Every length inside `.screen` is in board pixels.
- **`app.js`:** behavior. What each touch does, and which action it sends to the Mac.
- **`fonts/`:** Bebas Neue, used for the clock digits, and Font Awesome 5, which the board's transport icons are made from (the page has them as inline SVGs). Each comes with its license (SIL OFL 1.1).

## Rules

1. **Design first.** A change to how the UI looks or moves starts here, and lands in the same PR as the `ui/` change that implements it.
2. **Copy the numbers.** Positions, sizes, colors, durations and curves are all written out in `style.css`, and touch thresholds in `app.js`. Take them from there; don't measure a screenshot or eyeball it. This README points to them instead of repeating them, so there is only one copy to keep right.
3. **Never let the two drift.** If the board can't do what the design says (too slow, no such font, ...), change the design here with the user's OK. Don't quietly do something else in `ui/`.
4. **Keep it plain.** No framework, no build step, sample data only. It must keep opening with a double click.
5. **No options.** The page shows one design: no switches, variants or alternative modes. What the files show is the design.

## Reading the design

**Grid.** Three numbers place everything: the screen margin, the gutter and the tile padding. Between the margins, a row is either two equal halves or five buttons. All of this is defined at the top of the "Tokens" section in `style.css`. The comment at the top of the "Layout" section maps every block to its coordinates, and the file's header comment says how big a board pixel is.

**Type.** On the board every size and weight is its own bitmap font, so the design uses only four. They are listed with the type tokens in `style.css`.

**Fonts on the board.** `tools/make-fonts.py` converts the four fonts for LVGL, into `ui/fonts/`. The builds run it on their own.

- Text is San Francisco, the Mac's system font. Apple licenses it for Apple platforms only, so a converted copy can't be committed: it is converted from the local Mac at build time and stays out of git.
- What the browser does with San Francisco on its own is baked into the fonts: the optical size and tracking of each size, digits of equal width, and the raised colon in times (20px only).
- The title's `letter-spacing` is not baked in: it is part of its text style in `ui/theme.c`. LVGL only takes whole pixels.
- `sim/build/sidebox-sim --scene fonts` shows the four text fonts, to compare with a browser. Text in the browser looks a little heavier, because macOS thickens it when it draws it.

**Touch.** `app.js` is the reference for behavior. A few things are easy to miss:

- A button acts when the finger lifts, and only if it is still on the button (or within `SLOP_PX` of it). Dragging off cancels, dragging back presses it again.
- Volume and mute share one button. A tap mutes. A drag up or down stretches the button into a slider, and so does holding it still. The `VOLUME_*` constants say how far and how long.
- The drag is *relative*: the level moves by how far the finger moved, so a stray touch never jumps the volume.
- The slider closes on its own. While it is open, a touch anywhere else only closes it.
- Moving the level unmutes.
- "Previous" restarts the track once it is a few seconds in (`RESTART_AFTER_MS`).
- Play/pause flips at once, without waiting for the Mac. So do the macros that have an on and an off.

**Icons on the board.** They come from two places, and the builds convert both on their own.

- The transport icons and the music note are Font Awesome glyphs. `tools/make-fonts.py` puts them in two small fonts with only the ones `ui/` uses. The code calls them by LVGL's names (`LV_SYMBOL_PLAY`, ...), and the pixels are the same as in LVGL's built-in fonts.
- The speaker is drawn for this design. `tools/make-images.py` converts it from `index.html`, one image per path, into `ui/images/`.

**Backdrop.** The board can't blur, so the Mac sends a finished full-screen image: blurred, darkened, and dithered for the 16-bit panel. `host/sidebox_host/artwork.py` renders it with the numbers of `.backdrop` in `style.css`, so a change there has to be copied over. The simulator shows the same image for these three tracks.

## Motion

All durations and curves are in the "Motion" section at the end of `style.css`.

_Rule of thumb:_ things move only when touched or when something really changed. Nothing loops.

Big images never move or scale, because the board is too slow for that (it takes ~14ms just to redraw a 240px image). On a track change the title and artist slide in, the new art fades in quickly, and the backdrop cuts. While paused, the art only dims.

The motion is deliberately plain for now. Richer versions were tried (the art sliding in, shrinking while paused, the backdrop cross-fading) and set aside until the basics run on the board.

## History

The layout was picked from six boards (A to F) explored on a [design canvas](https://claude.ai/artifact/61F7YRDFU6WmnDSChpKuy4), which is private to the owner. `design/` started as board F on 2026-12-14. From then on, changes are made in this directory.

On 2026-12-15 the volume rail became a button, which freed its column. The player got wider, its transport moved next to the art, and the bottom row became buttons.
