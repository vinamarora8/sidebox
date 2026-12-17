# Player

What's playing in Spotify: the album art, title, artist and a progress bar, with buttons for play/pause and skipping tracks. You can also tap the art to play or pause, and swipe it sideways to skip. The art is also behind everything on the screen, blurred.

- **Previous** works like Spotify's own button: it restarts the track, unless you're in its first 3 seconds.
- **Play** opens Spotify if nothing is loaded there, and goes on with the last song. The button shows pause until the song is there. It goes back to play if the song doesn't come within 10 seconds, or if you tap it again.

## What it needs

- The Spotify desktop app.
- Permission to control Spotify. macOS asks for it the first time that the helper runs. Without it, the player says "No access to Spotify". To change it later, go to System Settings > Privacy & Security > Automation.

The helper reads Spotify through AppleScript, once a second and right away when Spotify posts a playback notification. The buttons are run in Spotify directly (not as system media keys, which macOS may send to another app).
