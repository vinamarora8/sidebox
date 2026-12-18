# Player

What's playing in Spotify: the album art, title, artist and a progress bar, with buttons for play/pause and skipping tracks. You can also tap the art to play or pause, and swipe it sideways to skip. The art is also behind everything on the screen, blurred.

- **Seek** by sliding anywhere along the bar, even while paused. The bar grows upwards and the elapsed time shows where you'll land. Lift to seek. A tap does nothing. If the song or layout changes under your finger, the drag is canceled.
- **Previous** works like Spotify's own button: it restarts the track, unless you're in its first 3 seconds.
- **Play** opens Spotify if nothing is loaded there, and goes on with the last song. The button shows pause until the song is there. It goes back to play if the song doesn't come within 10 seconds, or if you tap it again.
- **Like** with the heart on the artist's line: it adds the song to your Liked Songs, or takes it out. It's filled in green when the song is in there, also if you liked it in Spotify itself. Only with a Spotify account connected, and only for songs: there's no heart for podcasts or local files.

## What it needs

- The Spotify desktop app.
- Permission to control Spotify. macOS asks for it the first time that the helper runs. Without it, the player says "No access to Spotify", and its controls do nothing. To change it later, go to System Settings > Privacy & Security > Automation.

- For the heart: a Spotify account, connected in the player's settings in the Mac app. Without one, there's no heart.

The helper reads Spotify through AppleScript, once a second and right away when Spotify posts a playback notification. The buttons are run in Spotify directly (not as system media keys, which macOS may send to another app).

AppleScript can't like songs, so the heart uses Spotify's Web API, with your account. The Mac app keeps it in `spotify.json`, next to the layout file, and the helper refreshes its token there. The helper asks whether a song is in Liked Songs when it comes on, and every 30 seconds after that (for songs you like in Spotify itself).

## Settings

None. The Spotify account for liking songs is the same for every player, so it's connected in Sidebox's Settings (see [`configurator/`](../../configurator/README.md#what-it-does)).

## Protocol

This part is for working on the code. What the files in this folder are for is in [`widgets/README.md`](../README.md), and what all features share in [`docs/protocol.md`](../../docs/protocol.md).

### Widgets

| `type` | `w` x `h` |
|---|---|
| `player` | 532x322 |

### Actions

| Action | Params | Effect |
|---|---|---|
| `spotify.play_pause` | | Toggle playback in Spotify. With nothing loaded: open Spotify to play, or call that off if it's still opening |
| `spotify.next` | | Next track |
| `spotify.prev` | | Restart the track, or go to the previous one if this one has just started |
| `spotify.seek` | `position_ms` | Set the position in the loaded track, in whole milliseconds from 0 through `duration_ms`. Sent once on release. Leaves play/pause alone |
| `spotify.like` | `liked` | Add the loaded track to Liked Songs (`true`), or take it out (`false`). The board shows it at once; the next `spotify.state` confirms it |

### Topics

#### `spotify.state`

Sent on every change and at least once a second.

```json
{"topic": "spotify.state", "active": true, "playing": true, "title": "...", "artist": "...",
 "duration_ms": 215000, "position_ms": 12345, "liked": false}
```

```json
{"topic": "spotify.state", "active": false, "opening": false, "denied": false}
```

- `active`: false when Spotify isn't running or has nothing loaded. The player is then empty, and the other fields are these two:
  - `opening`: true while the helper is opening Spotify to play (see `spotify.play_pause`).
  - `denied`: true when macOS doesn't let the helper control Spotify.
- `liked`: whether the track is in Liked Songs. Left out when the helper doesn't know: with no Spotify account, for an episode or a local file, and until it has asked. Without it, the board shows no heart.
- Text is ASCII only for now (the board's fonts don't cover more); the helper folds accents.

#### `spotify.art` (BLOB)

Sent when the album art changes, and when `active` turns true again: the board drops the art once it's false.

```json
{"topic": "spotify.art", "w": 252, "h": 252, "format": "rgb565"}
```

- Data: `w*h` RGB565 pixels, little-endian. The board shows them unscaled, so the helper sends the size the player expects (`ART_SIDE` in [`widget.c`](widget.c)).

#### `spotify.backdrop` (BLOB)

Sent right after `spotify.art`: the same cover, blurred and darkened to go behind everything.

```json
{"topic": "spotify.backdrop", "w": 720, "h": 720, "format": "rgb565"}
```

- Data: as in `spotify.art`, at the size of the whole screen (1,036,800 bytes, which just fits in the 1 MiB a BLOB may have).
- The look comes from `.backdrop` in `design/theme.css`. The helper renders it (`host/sidebox_host/backdrop.py`), including the dithering that keeps the gradients smooth in 16-bit color. The board (`ui/backdrop.c`) shows the pixels as they are.
