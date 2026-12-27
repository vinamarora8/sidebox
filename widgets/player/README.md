# Player

What's playing in Spotify: the album art, title, artist and a progress bar, with buttons for play/pause and skipping tracks. You can also tap the art to play or pause, and swipe it sideways to skip. Both are off by default, so that a swipe there goes to another page: turn on **Swiping on album art** in the player's settings. By default the art is also behind everything, blurred. Turn off **Use blurred artwork** in the player's settings to keep it only on the player. The background stays while paused, and goes away once nothing is loaded in Spotify or the last player is removed.

- **Seek** by sliding anywhere along the bar, even while paused. The bar grows upwards and the elapsed time shows where you'll land. Lift to seek. A tap does nothing. If the song or layout changes under your finger, the drag is canceled.
- **Previous** works like Spotify's own button: it restarts the track, unless you're in its first 3 seconds.
- **Play** opens Spotify if nothing is loaded there, and goes on with the last song. The button shows pause until the song is there. It goes back to play if the song doesn't come within 10 seconds, or if you tap it again.
- **Like** with the heart on the artist's line: it adds the song to your Liked Songs, or takes it out. It's filled in green when the song is in there. A song you like in Spotify itself shows up with the next song. It's off by default: turn on **Show like button** in the player's settings, with a Spotify account connected. Only for songs: there's no heart for podcasts or local files.

## What it needs

- The Spotify desktop app.
- Permission to control Spotify. macOS asks for it the first time that the helper runs. Without it, the player says "No access to Spotify", and its controls do nothing. To change it later, go to System Settings > Privacy & Security > Automation.
- To like songs, you also need Spotify Premium. In Sidebox, click the gear, then **Connect…** next to **Spotify account**. Follow the steps to sign in. Click the player and turn on **Show like button**.

The helper reads Spotify through AppleScript, once a second and right away when Spotify posts a playback notification. The buttons are run in Spotify directly (not as system media keys, which macOS may send to another app).

AppleScript can't like songs, so the heart uses Spotify's Web API, with your account. The Mac app keeps it in `spotify.json`, next to the layout file, and the helper refreshes its token there. The helper asks whether a song is in Liked Songs when it comes on, and not again after that: Spotify only allows so many calls a day. When a call fails, it asks again a minute later. When Spotify says there were too many calls (429), it makes none until Spotify's `Retry-After` is over, which can be hours, and logs until when. Meanwhile there's no heart. It doesn't ask at all while no player has the heart turned on.

## Settings

| In the Mac app | In the [layout file](../../docs/protocol.md#layout) | Default | What it does |
|---|---|---|---|
| **Show like button** | `show_like` | `false` | The heart on the artist's line. Grayed out while no Spotify account is connected, or its login expired: then there's no heart, whatever it's set to, and the line below it links to Settings |
| **Swiping on album art** | `art_controls` | `false` | Swipe the art to skip tracks, and tap it to play or pause. While it's off, a tap does nothing, and a swipe goes to another page like anywhere else |
| **Use blurred artwork** | `background.artwork` at the top level | `true` | Show a blurred cover behind the widgets. All players share this choice, even if you remove them all and add one later. |

The Spotify account is the same for every player, so it's connected in Sidebox's Settings (see [`configurator/`](../../configurator/README.md#what-it-does)).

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
| `spotify.like` | `liked` | Add the loaded track to Liked Songs (`true`), or take it out (`false`). Only from a player with a heart. The board shows it at once; the next `spotify.liked` confirms it |

### Topics

#### `spotify.state`

Sent on every change and at least once a second.

```json
{"topic": "spotify.state", "active": true, "playing": true, "title": "...", "artist": "...",
 "duration_ms": 215000, "position_ms": 12345}
```

```json
{"topic": "spotify.state", "active": false, "opening": false, "denied": false}
```

- `active`: false when Spotify isn't running or has nothing loaded. The player is then empty, and the other fields are these two:
  - `opening`: true while the helper is opening Spotify to play (see `spotify.play_pause`).
  - `denied`: true when macOS doesn't let the helper control Spotify.
- Text is ASCII only for now (the board's fonts don't cover more); the helper folds accents.

#### `spotify.liked`

Sent to each player right after every `spotify.state`, since each can have the heart turned on or off.

```json
{"topic": "spotify.liked", "widget": "player-2", "liked": false}
```

- `widget`: the player's [name](../../docs/protocol.md#layout).
- `liked`: whether the track is in Liked Songs. Left out when that player gets no heart: its `show_like` is off, there's no Spotify account, nothing is loaded, it's an episode or a local file, or the helper hasn't asked yet, or couldn't (offline, too many calls).

#### `spotify.art_controls`

Sent to each player right after every `spotify.state`, since each can have its own setting. Until it comes, they're off.

```json
{"topic": "spotify.art_controls", "widget": "player-2", "on": true}
```

- `widget`: the player's [name](../../docs/protocol.md#layout).
- `on`: whether the art can be tapped to play or pause, and swiped to skip.

#### `spotify.art` (BLOB)

Sent when the album art changes, and when `active` turns true again: the board drops the art once it's false. The helper downloads the cover in the background, so with a bad connection it can come seconds after the track's `spotify.state`. Until then, the board keeps the last one.

```json
{"topic": "spotify.art", "w": 252, "h": 252, "format": "rgb565"}
```

- Data: `w*h` RGB565 pixels, little-endian. The board shows them unscaled, so the helper sends the size the player expects (`ART_SIDE` in [`widget.c`](widget.c)).

### Artwork

The provider offers the cover of what's loaded as its `artwork`, also while paused. It has none while nothing is loaded, while the track has no art, or while the cover can't be fetched. Until a new track's cover is downloaded, it's still the last one. The helper shows it behind everything while there's a player on the screen and the artwork switch is on. It's sent as [`backdrop.image`](../../docs/protocol.md#backdrop), not as one of the player's topics, so the board doesn't know that it's Spotify's.
