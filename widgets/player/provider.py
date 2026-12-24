"""Spotify: now playing + playback controls, through the desktop app's AppleScript interface.

Topics: spotify.state, spotify.liked and spotify.art_controls (one per player), spotify.art.
Actions: spotify.play_pause / next / prev / seek / like.
Also the cover of what's loaded as `artwork`, which the helper shows behind everything.

State is polled once a second, and immediately whenever Spotify posts its
"PlaybackStateChanged" notification, so play/pause and track changes show up right away.
Every property read is a ~17ms round trip to Spotify, and polls block the helper's loop (and
so the board's actions), so a poll reads only what changes during a track. The rest is reread
when the track changes.

With nothing loaded, play_pause opens Spotify. It loads the last song in about a second, but a
"play" from before that gets lost. So the helper keeps asking until it plays, and sends no track
until then.

macOS asks once for permission to control Spotify (Privacy & Security > Automation).

Whether a track is in Liked Songs comes from Spotify's Web API instead (library.py), with the
account that the user connected in the Mac app. A call takes 100-500ms, so they run on a worker
thread, one at a time, and the loop picks up the answers. Spotify allows only so many calls a day,
so it asks only when a track comes on and when the account changes, and again RETRY_S after a call
that failed. After a 429 that's only the library telling us to wait, without calling Spotify. Not
every so often: a like made in Spotify itself shows up with the next track. Only while a player has
the heart turned on in its settings (`show_like`): otherwise nobody asks.
"""

import io
import logging
import subprocess
import time
import urllib.request
from collections import OrderedDict
from concurrent.futures import Executor, Future, ThreadPoolExecutor
from dataclasses import dataclass
from http.client import HTTPException

import numpy as np
from Foundation import NSAppleScript, NSDistributedNotificationCenter, NSObject
from PIL import Image
from sidebox_host.applescript import compile_script
from sidebox_host.link import Link
from sidebox_host.pixels import rgb565
from sidebox_host.providers.base import Provider
from sidebox_host.text import board_text

from widgets.player.library import (
    ACCOUNT,
    Library,
    LibraryError,
    NoAccount,
    stamp_of,
)

ART_SIDE = 252  # px; must match ART_SIDE in widget.c
POLL_S = 1.0
OPENING_POLL_S = 0.1  # while Spotify is opening
OPEN_TIMEOUT_S = 10.0  # if it doesn't play by then, it won't (logged out, nothing played yet, ...)
NOT_AUTHORIZED = -1743  # AppleScript error: the user hasn't allowed controlling Spotify
RETRY_S = 60.0  # after a call about Liked Songs that failed: offline, ...
LIKABLE = "spotify:track:"  # what a track's id starts with. Not episodes, ads or local files

log = logging.getLogger(__name__)

SEP = "\x1f"  # ASCII unit separator, won't show up in track names

# Read scripts: AppleScript lists of values to read inside `tell application "Spotify"`.
# `as integer` rounds like `round`, which would cost another round trip: inside a tell block,
# `round` is sent to Spotify while coercions run locally.
POLL_VALUES = """{player state as string, ((player position) * 1000) as integer as string, ¬
    id of current track}"""  # ~50ms
TRACK_VALUES = """{id of current track, name of current track, artist of current track, ¬
    (duration of current track) as string, artwork url of current track}"""  # ~85ms

# Actions, run inside `tell application "Spotify"`
COMMANDS = {
    "spotify.play_pause": "playpause",
    "spotify.next": "next track",
    # Like Spotify's own button: restart the track, unless we're right at its start
    "spotify.prev": """
        if player position > 3 then
            set player position to 0
        else
            previous track
        end if""",
}
OPEN = ["/usr/bin/open", "-a", "Spotify"]  # unlike AppleScript, works without the permission


def _compile_read(values: str) -> NSAppleScript:
    """A script returning `values` joined by SEP, or "none" when nothing is loaded."""
    return compile_script(f"""
if application "Spotify" is not running then return "none"
tell application "Spotify"
    try
        set out to {values}
    on error message number code
        if code is {NOT_AUTHORIZED} then error message number code
        return "none"
    end try
end tell
set AppleScript's text item delimiters to (character id 31)
return out as string
""")


# Set by Spotify's distributed notification. A module global, because the observer is an
# Objective-C object.
_changed = False


class _Observer(NSObject):
    def playbackChanged_(self, note):
        global _changed
        _changed = True


def _compile_command(body: str) -> NSAppleScript:
    """A script that runs `body` in Spotify. Never launches it, hence the `if`."""
    return compile_script(
        f'if application "Spotify" is running then\n'
        f'tell application "Spotify"\n{body}\nend tell\nend if'
    )


def read_cover(image_bytes: bytes) -> Image.Image:
    """Decode a cover, at the size of the art: enough for the backdrop too, and cheap to keep."""
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as e:  # there's no list of what a broken image can raise
        raise ValueError("it isn't an image") from e
    return img.resize((ART_SIDE, ART_SIDE), Image.LANCZOS)


def art(cover: Image.Image) -> bytes:
    return rgb565(np.asarray(cover))


def is_liked(library: Library, uri: str) -> bool | None:
    """On the worker thread. None: there's no account to ask."""
    try:
        return library.contains(uri)
    except NoAccount:
        return None


def set_liked(library: Library, uri: str, liked: bool) -> bool | None:
    """On the worker thread. What it is now, if Spotify took it."""
    try:
        library.set_liked(uri, liked)
    except NoAccount:
        return None
    return liked


@dataclass
class Asking:
    """A call about whether a track is liked, on the worker thread: is_liked() or set_liked()."""

    future: Future[bool | None]
    uri: str
    like: bool  # it's a like or an unlike from the board
    before: bool | None  # what it was before that like: what to go back to if it fails
    stale: bool = False  # a like came after it, so its answer may be old


class Spotify(Provider):
    name = "spotify"
    widgets = ("player",)

    def __init__(self) -> None:
        self.poll_script = _compile_read(POLL_VALUES)
        self.track_script = _compile_read(TRACK_VALUES)
        self.commands = {action: _compile_command(body) for action, body in COMMANDS.items()}
        self.play_script = _compile_command("play")
        self.pause_script = _compile_command("pause")
        self.observer = _Observer.new()  # must stay referenced to keep receiving
        NSDistributedNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            self.observer, "playbackChanged:", "com.spotify.client.PlaybackStateChanged", None
        )
        # Covers, not the images made from them. The same object for the same URL, which tells the
        # backdrop that it's the same art
        self.cover_cache: OrderedDict[str, Image.Image] = OrderedDict()
        self.cover: Image.Image | None = None  # of what's loaded, if it could be fetched
        self.sent_art_url: str | None = None
        self.track_id: str | None = None
        self.track: dict = {}  # the current track's fields in spotify.state
        self.art_url: str | None = None
        self.active = False  # what the board was told last
        self.open_deadline: float | None = None  # set while Spotify is opening, to play
        self.next_poll = 0.0
        self.last_desc = ""
        self.denied = False  # macOS doesn't let the helper control Spotify
        self.library = Library(ACCOUNT)
        self.worker: Executor = ThreadPoolExecutor(max_workers=1)
        self.asking: list[Asking] = []  # in the order they finish
        self.liked_uri = ""  # the track that `liked` is about
        self.liked: bool | None = None  # None: we don't know, so the board shows no heart
        self.ask_again: float | None = None  # after a failed call; None: only for another track
        self.account_stamp: tuple | None = None  # of the account's file, the last time we asked
        self.last_library_error = ""
        self.show_like: dict[str, bool] = {}  # whether each player has a heart, by its name
        self.art_controls: dict[str, bool] = {}  # whether its art can be tapped and swiped

    def on_settings(self, widgets: list[dict]) -> None:
        self.show_like = {
            widget["name"]: widget.get("settings", {}).get("show_like") is True
            for widget in widgets
        }
        self.art_controls = {
            widget["name"]: widget.get("settings", {}).get("art_controls") is True
            for widget in widgets
        }
        self.next_poll = 0.0  # show it right away

    @property
    def artwork(self) -> Image.Image | None:
        return self.cover

    def on_connect(self, board: Link) -> None:
        self.sent_art_url = None
        self.cover = None  # or it would stay, if the track has no art by now
        self.refresh(board)

    def tick(self, board: Link, now: float) -> None:
        if self.take_answers() or _changed or now >= self.next_poll:
            self.refresh(board)

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        if action == "spotify.like":
            if self.show_like.get(msg.get("widget")):  # only from a player with a heart
                self.like(board, msg.get("liked"))
            return
        script = self.commands.get(action)
        if action == "spotify.seek":
            position = msg.get("position_ms")
            if not self.active or type(position) is not int:
                return
            duration = self.track["duration_ms"]
            if duration <= 0 or not 0 <= position <= duration:
                return
            # Spotify takes seconds. Divide in AppleScript so the decimal separator doesn't matter.
            script = _compile_command(f"set player position to ({position} / 1000)")
        if script is None:
            log.warning("unknown action %s", action)
            return
        log.info("%s", action)
        if action == "spotify.play_pause" and not self.active:
            self.toggle_opening()
        else:
            self.tell(script)
        self.refresh(board)  # report the new state right away

    def like(self, board: Link, liked: object) -> None:
        """Add the track to Liked Songs or take it out. Shows it right away, like the board."""
        uri = self.track_id
        if (
            type(liked) is not bool
            or not self.active
            or self.liked is None
            or uri != self.liked_uri
        ):
            return  # the board had no heart to tap
        log.info("spotify.like %s", liked)
        for asking in self.asking:
            asking.stale = asking.stale or asking.uri == uri
        self.ask(uri, set_liked, liked, before=self.liked)
        self.liked = liked
        self.refresh(board)

    def ask(self, uri: str, call, *args, before: bool | None = None) -> None:
        future = self.worker.submit(call, self.library, uri, *args)
        self.asking.append(Asking(future, uri, like=call is set_liked, before=before))
        self.ask_again = None

    def keep_asking(self) -> None:
        """Ask whether the track is liked, if it's time to."""
        if not any(self.show_like.values()):
            self.liked_uri, self.liked = "", None  # it may be old once a heart is back
            return
        uri = self.track_id or ""
        if not uri.startswith(LIKABLE) or any(asking.uri == uri for asking in self.asking):
            return
        stamp = stamp_of(self.library.file)
        if uri != self.liked_uri:
            self.liked_uri, self.liked = uri, None
        elif stamp == self.account_stamp and (
            self.ask_again is None or time.monotonic() < self.ask_again
        ):
            return
        self.account_stamp = stamp
        self.ask(uri, is_liked)

    def take_answers(self) -> bool:
        """Whether the track's `liked` changed with the calls that finished."""
        changed = False
        while self.asking and self.asking[0].future.done():
            asking = self.asking.pop(0)
            try:
                liked = asking.future.result()
                self.last_library_error = ""
            except LibraryError as e:
                if str(e) != self.last_library_error:  # say it once, not every RETRY_S
                    log.warning("Liked Songs: %s", e)
                self.last_library_error = str(e)
                if asking.uri == self.liked_uri:
                    self.ask_again = time.monotonic() + RETRY_S
                if not asking.like:
                    continue  # keep what we knew
                liked = asking.before
            if asking.uri == self.liked_uri and not asking.stale and liked != self.liked:
                self.liked = liked
                changed = True
        return changed

    def toggle_opening(self) -> None:
        if self.open_deadline is None:
            subprocess.Popen(OPEN)  # without waiting for it to be open
            self.open_deadline = time.monotonic() + OPEN_TIMEOUT_S
        else:
            self.open_deadline = None
            self.tell(self.pause_script)  # it may have started just now

    def refresh(self, board: Link) -> None:
        global _changed
        _changed = False

        state, art_url = self.read()
        if self.open_deadline is not None:
            state = self.keep_opening(state)
        self.active = state["active"]
        if self.active:
            self.keep_asking()
        self.next_poll = time.monotonic() + (
            POLL_S if self.open_deadline is None else OPENING_POLL_S
        )
        desc = (
            f"{'playing' if state['playing'] else 'paused'}: {state['title']} - {state['artist']}"
            if state["active"]
            else "nothing playing"
        )
        if desc != self.last_desc:
            log.info("%s", desc)
            self.last_desc = desc

        board.send("spotify.state", **state)
        self.send_liked(board)
        for name, on in self.art_controls.items():
            board.send("spotify.art_controls", widget=name, on=on)
        if not state["active"]:
            self.sent_art_url = None  # the board drops its art
            self.cover = None
        elif board.connected and art_url != self.sent_art_url:
            # Without a URL, there's no art to show behind everything (yet). The player keeps
            # what it has
            self.cover = self.fetch_cover(art_url) if art_url else None
            if self.cover is not None:
                board.send_blob(
                    "spotify.art", art(self.cover), w=ART_SIDE, h=ART_SIDE, format="rgb565"
                )
            # Fetched again on the next poll if it failed
            self.sent_art_url = art_url if self.cover is not None else None

    def send_liked(self, board: Link) -> None:
        """Each player's heart, after every spotify.state: it may have guessed wrong after a tap."""
        known = self.active and self.liked is not None and self.liked_uri == self.track_id
        for name, show in self.show_like.items():
            liked = {"liked": self.liked} if show and known else {}
            board.send("spotify.liked", widget=name, **liked)

    def keep_opening(self, state: dict) -> dict:
        """One more try to get Spotify to play. Returns what to tell the board meanwhile."""
        if state.get("playing") or self.denied:
            self.open_deadline = None
            return state
        if time.monotonic() >= self.open_deadline:
            log.warning("Spotify doesn't start playing")
            self.open_deadline = None
            return state
        self.tell(self.play_script)
        return {"active": False, "opening": True, "denied": False}

    def nothing_loaded(self) -> tuple[dict, None]:
        return {"active": False, "opening": False, "denied": self.denied}, None

    def read(self) -> tuple[dict, str | None]:
        """Spotify's current state (as sent to the board) and artwork URL."""
        polled = self.run(self.poll_script)
        if polled is None:
            return self.nothing_loaded()
        player_state, position, track_id = polled
        if player_state == "stopped":
            return self.nothing_loaded()
        # Also reread while there's no art URL: Spotify may not have filled it in yet
        if track_id != self.track_id or self.art_url is None:
            if not self.read_track():
                return self.nothing_loaded()
            if track_id != self.track_id:
                # The track changed between the two reads: poll again, so the state and position
                # belong to the track just read
                polled = self.run(self.poll_script)
                if polled is None:
                    return self.nothing_loaded()
                player_state, position, _ = polled
        state = {
            "active": True,
            "playing": player_state == "playing",
            **self.track,
            "position_ms": int(position or 0),
        }
        return state, self.art_url

    def read_track(self) -> bool:
        """Reread the current track's info. False if Spotify has nothing loaded."""
        fields = self.run(self.track_script)
        if fields is None:
            return False
        # Keyed by the id read here, not the polled one, in case the track just changed
        self.track_id, title, artist, duration, art_url = fields
        self.track = {
            "title": board_text(title),
            "artist": board_text(artist),
            "duration_ms": int(duration or 0),
        }
        self.art_url = art_url or None
        return True

    def tell(self, script: NSAppleScript) -> None:
        """Run a command."""
        result, err = script.executeAndReturnError_(None)
        if result is None:
            log.warning("Spotify command failed: %s", err)

    def run(self, script: NSAppleScript) -> list[str] | None:
        """Run a read script. None if Spotify isn't running or has nothing loaded."""
        result, err = script.executeAndReturnError_(None)
        # Keep running when denied: the other providers still work, and access may be granted
        # later without a restart
        denied = result is None and (err or {}).get("NSAppleScriptErrorNumber") == NOT_AUTHORIZED
        if denied and not self.denied:
            log.warning(
                "not allowed to control Spotify; allow it in System Settings > "
                "Privacy & Security > Automation"
            )
        self.denied = denied
        if result is None:
            return None  # also when Spotify quit mid-call
        out = result.stringValue()
        return None if out == "none" else out.split(SEP)

    def fetch_cover(self, url: str) -> Image.Image | None:
        if url in self.cover_cache:
            self.cover_cache.move_to_end(url)
            return self.cover_cache[url]
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                cover = read_cover(resp.read())
        except (OSError, HTTPException, ValueError) as e:  # network errors, bad image data
            log.warning("could not fetch album art: %s", e)
            return None
        self.cover_cache[url] = cover
        if len(self.cover_cache) > 16:
            self.cover_cache.popitem(last=False)
        return cover
