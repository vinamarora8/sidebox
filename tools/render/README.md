# Product pictures

`make.py` renders the sidebox on a desk, next to a mechanical keyboard, with any picture on its screen. The picture at the top of the main [README](../../README.md) is made with it.

It renders on the GPU of a Mac. It uses Blender, but there's nothing to install: [uv](https://docs.astral.sh/uv/) downloads it as a Python package the first time (~250MB).

## Running

Everything here runs from the top of the repo.

1. Get a picture for the screen. It can be any square image, e.g. a screenshot from the [simulator](../../docs/development.md#simulator):
   ```bash
   sim/build/sidebox-sim --layout host/sidebox_host/default_layout.json --time 2026-12-15T09:41:00 --screenshot screen.png
   ```
2. Take a quick look, which takes ~10 seconds:
   ```bash
   tools/render/make.py screen.png out.png --width 1200 --samples 64
   ```
3. Render the real one, in 4K. This takes ~3 minutes on an M4 Pro:
   ```bash
   tools/render/make.py screen.png out.png
   ```

with
- `--shot`: where the camera is. `hero` (the default) or `close`.
- `--width`: the width of the picture in pixels, 3840 by default. The height follows from the shot.
- `--samples`: how long to work on each pixel, 512 by default. More is cleaner but slower.
- `--blend`: also save the scene to this file, to change something by hand in Blender.

> [!TIP]
> An image that's bigger than the real screen (720x720) looks sharper, mostly in the close shot.

## Updating the picture in the README

When the design changes, make it again. It's the `hero` shot, only smaller, with the widgets in `layout.json` and the simulator's third song playing:

```bash
sim/build/sidebox-sim --layout tools/render/layout.json --time 2026-12-15T09:40:50 --tap 653,438 --tap 653,438 --wait 14000 --screenshot screen.png
# ^ taps next twice, and lets the song play for a bit. The clock says 9:41 by then
tools/render/make.py screen.png hero.png --width 1800   # takes ~45 seconds
sips -s format jpeg -s formatOptions 85 hero.png --out assets/hero.jpg
```

## What's in the scene

All the models are made in `make.py`. The size of the sidebox and its screen are from Waveshare's drawing. The ports, the speaker holes and the edge of the glass are estimated from their photos.

The rest is downloaded into `~/Library/Caches/sidebox/render` the first time (~50MB). All of it is free to use, also commercially:

| What | From | License |
|---|---|---|
| Wood of the desk | [Oak Veneer 04](https://polyhaven.com/a/oak_veneer_04), Poly Haven | CC0 |
| Light of the room | [Photo Studio Loft Hall](https://polyhaven.com/a/photo_studio_loft_hall), Poly Haven | CC0 |
| Font on the keys | [Fira Sans](https://fonts.google.com/specimen/Fira+Sans), Google Fonts | SIL OFL 1.1 |
