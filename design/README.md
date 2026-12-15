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
- **`fonts/`:** Bebas Neue, used for the clock digits, with its license (SIL OFL 1.1).

## Rules

1. **Design first.** A change to how the UI looks or moves starts here, and lands in the same PR as the `ui/` change that implements it.
2. **Copy the numbers.** Positions, sizes, colors, durations and curves are all written out in `style.css`. Take them from there; don't measure a screenshot or eyeball it.
3. **Never let the two drift.** If the board can't do what the design says (too slow, no such font, ...), change the design here with the user's OK. Don't quietly do something else in `ui/`.
4. **Keep it plain.** No framework, no build step, sample data only. It must keep opening with a double click.
5. **No options.** The page shows one design: no switches, variants or alternative modes. Open questions are listed in this README, not built into the page.

## Reading the design

**Grid.** Three numbers place everything:

| Name | Value | Meaning |
|---|---|---|
| Screen margin | 24px | Screen edge to the nearest element, on all four sides |
| Gutter | 28px | Between neighbouring blocks, both ways |
| Tile padding | 20px | Tile edge to the nearest ink inside it |

The comment at the top of the "Layout" section in `style.css` maps every block to its coordinates. The panel is 720x720 and 4" across, so 10px is about 1mm.

**Type.** On the board every size and weight is its own bitmap font, so the design uses only four: 20px regular, 24px regular, 40px semibold, and the clock digits (Bebas Neue at 138px, only `0-9` and `:`).

**Touch.** `app.js` is the reference for behavior. A few things are easy to miss:

- The volume rail is a *relative* drag: the level moves by how far the finger moved, so a stray touch never jumps the volume.
- Moving the level unmutes.
- "Previous" restarts the track once it is more than 3s in.
- Play/pause flips at once, without waiting for the Mac.

## Motion

All durations and curves are in the "Motion" section at the end of `style.css`.

_Rule of thumb:_ things move only when touched or when something really changed. Nothing loops.

Big images never move or scale, because the board is too slow for that (it takes ~14ms just to redraw a 240px image). On a track change the title and artist slide in, the new art fades in over 180ms, and the backdrop cuts. While paused, the art only dims.

The motion is deliberately plain for now. Richer versions were tried (the art sliding in, shrinking while paused, the backdrop cross-fading) and set aside until the basics run on the board.

## What the board does not have yet

| In the design | Needs |
|---|---|
| Volume rail and mute | A topic with the Mac's volume and mute state, and actions to set them. `app.js` uses `volume.set` and `volume.mute` as proposed names; define the real ones in `docs/protocol.md`. |
| Claude usage | A topic with the percent used of each limit (session, weekly, Fable). |
| Blurred backdrop | The board can't blur. The Mac sends a finished 720x720 image: blurred, darkened, and dithered for the 16-bit panel. |
| Clock digits | Bebas Neue converted to an LVGL font at 138px, digits and colon only. |
| Rounded transport icons | Nothing: they are LVGL's built-in symbols at 36px, as in the firmware today. |

## Not decided yet

- **Text font on the board.** The design uses the Mac's system font (San Francisco). Apple licenses it for Apple platforms only, so a converted copy can't be committed here. Either convert it from the local Mac at build time and keep the output out of git, or use Inter, which is open and looks nearly the same.
- **Mute icon height.** The mute button rests on the bottom margin, so its icon sits 10px lower than the transport icons. Raising it lines the icons up but leaves it 34px from the bottom edge.

## History

The layout was picked from six boards (A to F) explored on a [design canvas](https://claude.ai/artifact/61F7YRDFU6WmnDSChpKuy4), which is private to the owner. `design/` matches board F as of 2026-12-14. From here on, changes are made in this directory.
