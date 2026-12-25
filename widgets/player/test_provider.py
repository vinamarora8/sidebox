"""The Spotify provider: playback controls, opening Spotify, Liked Songs and what the board is
told."""

import logging
import re
from concurrent.futures import Future
from pathlib import Path

import pytest
from sidebox_host.applescript import compile_script

from widgets.player import covers
from widgets.player import provider as spotify
from widgets.player.library import Library, LibraryError
from widgets.player.provider import NOT_AUTHORIZED, OPEN_TIMEOUT_S, RETRY_S, Spotify
from widgets.player.test_library import ACCOUNT, TOO_MANY, WebApi, write

TRACK = "spotify:track:6rqhFgbbKwnb9MLmUQDhG6"

EMPTY = {"active": False, "opening": False, "denied": False}
OPENING = {"active": False, "opening": True, "denied": False}
DENIED = {"active": False, "opening": False, "denied": True}


class Board:
    """Stands in for Link: remembers the latest state, each player's heart, whether its art has
    controls, and which images it was sent."""

    connected = True

    def __init__(self) -> None:
        self.state: dict = {}
        self.hearts: dict[str, dict] = {}  # the last spotify.liked of each player, by its name
        self.art_controls: dict[str, bool] = {}  # by the player's name
        self.images: list[str] = []

    def send(self, topic: str, **fields) -> None:
        if topic == "spotify.liked":
            self.hearts[fields.pop("widget")] = fields
            return
        if topic == "spotify.art_controls":
            self.art_controls[fields["widget"]] = fields["on"]
            return
        assert topic == "spotify.state"
        assert "liked" not in fields  # it's each player's own
        self.state = fields

    def liked(self, name: str = "player") -> bool | None:
        """What the player's heart shows. None: there's none."""
        return self.hearts[name].get("liked")

    def send_blob(self, topic: str, data: bytes, **fields) -> None:
        self.images.append(topic)


class Worker:
    """Stands in for the provider's worker threads: runs what it was given when told to."""

    def __init__(self) -> None:
        self.waiting: list[tuple[Future, tuple]] = []

    def submit(self, call, *args) -> Future:
        future: Future = Future()
        self.waiting.append((future, (call, *args)))
        return future

    def run(self) -> None:
        waiting, self.waiting = self.waiting, []
        for future, (call, *args) in waiting:
            try:
                future.set_result(call(*args))
            except (LibraryError, OSError) as e:
                future.set_exception(e)


class Mac:
    """A Mac with Spotify on it, and the provider running like in the helper's main loop. Spotify's
    Web API answers right away."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, account: Path) -> None:
        self.now = 100.0  # time.monotonic()
        self.slept = 0.0  # time.time() goes on while the Mac sleeps, time.monotonic() doesn't
        self.player: str | None = None  # Spotify's player state, None: nothing loaded
        self.track = TRACK  # the id of what's loaded
        self.loads = True  # whether Spotify loads the last song once it's open
        self.art_url = "https://cover"  # of the loaded track, "" while Spotify has none
        self.covers = {"https://cover": "cover"}  # what can be fetched
        self.opened = 0  # how often it was
        self.api = WebApi()
        self.account = account  # no file: no account
        monkeypatch.setattr(spotify, "ACCOUNT", account)
        self.provider = Spotify()
        self.provider.library = Library(account, self.api)
        self.worker = self.provider.worker = self.provider.covers.worker = Worker()
        self.board = Board()
        self.provider.on_settings([{"name": "player", "settings": {"show_like": True}}])
        monkeypatch.setattr(spotify.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(spotify.time, "time", lambda: self.now + self.slept)
        monkeypatch.setattr(spotify.subprocess, "Popen", self.open)
        monkeypatch.setattr(self.provider, "run", self.run)
        monkeypatch.setattr(self.provider, "tell", self.tell)
        monkeypatch.setattr(covers, "download", self.download)
        monkeypatch.setattr(spotify, "art", lambda cover: b"")
        self.provider.on_connect(self.board)

    def open(self, command: list[str]) -> None:
        self.opened += 1

    def run(self, script) -> list[str] | None:
        if self.player is None:
            return None
        if script is self.provider.poll_script:
            return [self.player, "84000", self.track]
        return [self.track, "Low Tide", "Marlowe Park", "221000", self.art_url]

    def tell(self, script) -> None:
        if self.player is None:
            return  # too early: Spotify ignores it
        if script is self.provider.play_script:
            self.player = "playing"
        elif script is self.provider.pause_script:
            self.player = "paused"

    def download(self, url: str) -> str:
        assert url, "nothing to download"
        if url not in self.covers:
            raise OSError("offline")
        return self.covers[url]

    def play_with_cover(self, url: str) -> None:
        """Another track comes on."""
        self.art_url = url
        self.provider.track_id = None

    def tap_play(self) -> None:
        self.provider.on_action(self.board, "spotify.play_pause", {})

    def tap_heart(self, liked: bool, widget: str = "player") -> None:
        self.provider.on_action(self.board, "spotify.like", {"liked": liked, "widget": widget})

    def connect(self) -> None:
        write(self.account, ACCOUNT)

    def wait(self, seconds: float) -> None:
        end = self.now + seconds
        while self.now < end:
            self.now += 0.02
            self.worker.run()
            self.provider.tick(self.board, self.now)


@pytest.fixture
def mac(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mac:
    """With a player that has the heart turned on."""
    return Mac(monkeypatch, tmp_path / "spotify.json")


@pytest.fixture
def playing(mac: Mac) -> Mac:
    """A song plays, and an account is connected."""
    mac.connect()
    mac.player = "playing"
    mac.wait(1.1)
    return mac


def test_nothing_loaded(mac: Mac):
    assert mac.board.state == EMPTY
    mac.wait(3)
    assert mac.board.state == EMPTY
    assert mac.opened == 0


def test_play_opens_spotify_and_plays(mac: Mac):
    mac.tap_play()
    assert mac.opened == 1
    assert mac.board.state == OPENING
    mac.wait(1)
    assert mac.board.state == OPENING

    mac.player = "paused"  # the last song is there
    mac.provider.refresh(mac.board)
    assert mac.board.state == OPENING  # not a paused song, it's about to play
    mac.wait(0.2)
    assert mac.board.state["playing"]
    assert mac.board.state["title"] == "Low Tide"
    assert mac.opened == 1


def test_second_tap_calls_it_off(mac: Mac):
    mac.tap_play()
    mac.wait(0.5)
    mac.tap_play()
    assert mac.board.state == EMPTY
    mac.player = "paused"
    mac.wait(2)
    assert mac.player == "paused"
    assert mac.board.state["active"]


def test_gives_up_when_nothing_plays(mac: Mac):
    mac.tap_play()
    mac.wait(OPEN_TIMEOUT_S - 1)
    assert mac.board.state == OPENING
    mac.wait(2)
    assert mac.board.state == EMPTY


def test_play_pause_with_a_song_does_not_open_anything(mac: Mac):
    mac.player = "playing"
    mac.wait(1.1)
    mac.tap_play()
    assert mac.opened == 0


@pytest.mark.parametrize("player", ["playing", "paused"])
def test_seek_sets_seconds_and_polls_right_away(mac: Mac, monkeypatch, player):
    mac.player = player
    mac.wait(1.1)
    commands = []
    monkeypatch.setattr(mac.provider, "tell", lambda script: commands.append(script.source()))
    mac.board.state = {}
    mac.provider.on_action(mac.board, "spotify.seek", {"position_ms": 110500})
    assert len(commands) == 1
    assert "set player position to (110500 / 1000)" in commands[0]
    assert mac.board.state["playing"] == (player == "playing")


@pytest.mark.parametrize("position", [None, True, "1", 1.5, -1, 221001])
def test_ignore_invalid_seeks(mac: Mac, monkeypatch, position):
    mac.player = "playing"
    mac.wait(1.1)
    monkeypatch.setattr(mac.provider, "tell", lambda script: pytest.fail("unexpected command"))
    mac.provider.on_action(mac.board, "spotify.seek", {"position_ms": position})


def test_ignore_seek_without_a_song(mac: Mac, monkeypatch):
    monkeypatch.setattr(mac.provider, "tell", lambda script: pytest.fail("unexpected command"))
    mac.provider.on_action(mac.board, "spotify.seek", {"position_ms": 0})
    assert mac.opened == 0


def test_art_is_sent_again_after_nothing_was_loaded(mac: Mac):
    mac.player = "playing"
    mac.wait(3)
    assert mac.board.images == ["spotify.art"]
    mac.player = None
    mac.wait(1.1)
    mac.player = "playing"
    mac.wait(1.1)
    assert mac.board.images == ["spotify.art"] * 2


def test_art_is_sent_again_when_the_player_is_added(mac: Mac):
    mac.player = "playing"
    mac.wait(3)
    mac.provider.on_connect(mac.board)
    mac.wait(3)
    assert mac.board.images == ["spotify.art"] * 2


# --- The art behind everything -------------------------------------------------------------------


@pytest.mark.parametrize("player", ["playing", "paused"])
def test_artwork_while_a_track_is_loaded(mac: Mac, player):
    assert mac.provider.artwork is None
    mac.player = player
    mac.wait(1.1)
    assert mac.provider.artwork == "cover"


def test_no_artwork_once_nothing_is_loaded(mac: Mac):
    mac.player = "playing"
    mac.wait(1.1)
    mac.player = None
    mac.wait(1.1)
    assert mac.provider.artwork is None


def test_no_artwork_for_a_track_without_art(mac: Mac):
    mac.player = "playing"
    mac.wait(1.1)
    mac.art_url = ""
    mac.provider.track_id = None  # another track
    mac.wait(1.1)
    assert mac.provider.artwork is None
    assert mac.board.images == ["spotify.art"]  # the player keeps what it has

    mac.art_url = "https://cover"  # back to the first one
    mac.wait(1.1)
    assert mac.provider.artwork == "cover"


def test_no_artwork_after_reconnecting_to_a_track_without_art(mac: Mac):
    mac.player = "playing"
    mac.wait(1.1)
    mac.art_url = ""
    mac.provider.track_id = None  # another track
    mac.provider.on_connect(mac.board)
    assert mac.provider.artwork is None


def test_no_artwork_while_the_cover_cant_be_fetched(mac: Mac):
    mac.art_url = "https://offline"
    mac.player = "playing"
    mac.wait(1.1)
    assert mac.provider.artwork is None
    mac.covers["https://offline"] = "fetched later"
    mac.wait(1.1)
    assert mac.provider.artwork == "fetched later"
    assert mac.board.images == ["spotify.art"]


def test_last_cover_stays_until_the_next_one_is_here(mac: Mac):
    mac.player = "playing"
    mac.wait(1.1)
    mac.play_with_cover("https://next")
    mac.provider.refresh(mac.board)
    mac.provider.tick(mac.board, mac.now)  # starts the download
    assert mac.provider.artwork == "cover"
    assert mac.board.images == ["spotify.art"]
    mac.covers["https://next"] = "next"
    mac.wait(0.1)
    assert mac.provider.artwork == "next"
    assert mac.board.images == ["spotify.art"] * 2


def test_art_after_two_taps_at_once(mac: Mac):
    """The loop handles both before the next tick. Spotify has nothing loaded for a moment, so the
    board drops its art."""
    mac.player = "playing"
    mac.wait(1.1)
    mac.player = None
    mac.provider.refresh(mac.board)
    assert mac.board.state == EMPTY
    assert mac.provider.artwork is None
    mac.player = "playing"
    mac.provider.refresh(mac.board)
    mac.wait(0.1)
    assert mac.board.images == ["spotify.art"] * 2
    assert mac.provider.artwork == "cover"


def test_board_leaves_during_a_download(mac: Mac):
    mac.covers["https://next"] = "next"
    mac.player = "playing"
    mac.wait(1.1)
    mac.play_with_cover("https://next")
    mac.provider.refresh(mac.board)
    mac.provider.tick(mac.board, mac.now)  # starts the download
    mac.board.connected = False
    mac.wait(3)
    assert mac.board.images == ["spotify.art"]
    mac.board.connected = True
    mac.provider.on_connect(mac.board)
    mac.wait(3)
    assert mac.board.images == ["spotify.art"] * 2
    assert mac.provider.artwork == "next"


def test_last_cover_stays_also_if_the_next_one_failed_before(mac: Mac):
    mac.player = "playing"
    mac.wait(1.1)
    mac.play_with_cover("https://next")
    mac.wait(1.1)  # offline
    mac.play_with_cover("https://cover")
    mac.wait(1.1)
    mac.covers["https://next"] = "next"
    mac.play_with_cover("https://next")
    mac.provider.refresh(mac.board)
    mac.provider.tick(mac.board, mac.now)  # starts the download
    assert mac.provider.artwork == "cover"
    mac.wait(0.1)
    assert mac.provider.artwork == "next"


def test_back_to_the_last_track_from_one_whose_cover_cant_be_fetched(mac: Mac):
    mac.player = "playing"
    mac.wait(1.1)
    mac.play_with_cover("https://offline")
    mac.wait(1.1)
    assert mac.provider.artwork is None
    mac.play_with_cover("https://cover")
    mac.wait(1.1)
    assert mac.provider.artwork == "cover"


def test_denied(monkeypatch: pytest.MonkeyPatch):
    board = Board()
    provider = Spotify()
    # What the read scripts do, without needing a Mac that denies it
    provider.poll_script = compile_script(f'error "Not authorized" number {NOT_AUTHORIZED}')
    provider.on_connect(board)
    assert board.state == DENIED

    monkeypatch.setattr(spotify.subprocess, "Popen", lambda command: None)
    provider.on_action(board, "spotify.play_pause", {})
    assert board.state == DENIED

    provider.poll_script = compile_script('return "none"')
    provider.refresh(board)
    assert board.state == EMPTY


def test_read_scripts_pass_on_that_they_are_denied(monkeypatch: pytest.MonkeyPatch):
    sources = []
    monkeypatch.setattr(spotify, "compile_script", sources.append)
    spotify._compile_read(f'1\nerror "Not authorized" number {NOT_AUTHORIZED}')
    # Any app that's always running will do in place of Spotify
    script = compile_script(sources[0].replace('"Spotify"', '"Finder"'))
    provider = Spotify.__new__(Spotify)
    provider.denied = False
    assert provider.run(script) is None
    assert provider.denied


# --- Liked Songs ---------------------------------------------------------------------------------


@pytest.mark.parametrize("liked", [False, True])
def test_liked(playing: Mac, liked: bool):
    if liked:
        playing.api.liked.add(TRACK)
    playing.track = "spotify:track:another"  # it's asked when a song comes on
    playing.wait(1.1)
    assert playing.board.liked() is False
    playing.track = TRACK
    playing.wait(1.1)
    assert playing.board.liked() is liked


def test_not_known_until_asked(playing: Mac):
    playing.track = "spotify:track:another"
    playing.provider.refresh(playing.board)
    assert playing.board.liked() is None
    playing.wait(0.1)
    assert playing.board.liked() is False


def test_like_and_unlike(playing: Mac):
    playing.tap_heart(True)
    assert playing.board.liked() is True  # at once
    playing.wait(0.1)
    assert playing.api.liked == {TRACK}
    assert playing.board.liked() is True

    playing.tap_heart(False)
    assert playing.board.liked() is False
    playing.wait(0.1)
    assert playing.api.liked == set()
    assert playing.board.liked() is False
    assert playing.api.calls[-2:] == [f"PUT library {TRACK}", f"DELETE library {TRACK}"]


def test_an_older_answer_does_not_undo_a_like(playing: Mac):
    playing.connect()  # another account
    playing.provider.refresh(playing.board)  # asks again, but doesn't have the answer yet
    playing.tap_heart(True)
    playing.worker.run()
    playing.provider.tick(playing.board, playing.now)
    assert playing.board.liked() is True
    assert playing.api.calls[-2:] == [f"GET contains {TRACK}", f"PUT library {TRACK}"]


def test_likes_made_in_spotify_show_up_with_the_next_song(playing: Mac):
    """Spotify allows only so many calls a day, so it doesn't ask every so often."""
    calls = len(playing.api.calls)
    playing.api.liked |= {TRACK, "spotify:track:next"}
    playing.wait(10 * RETRY_S)
    assert playing.board.liked() is False
    assert len(playing.api.calls) == calls
    playing.track = "spotify:track:next"
    playing.wait(1.1)
    assert playing.board.liked() is True


@pytest.mark.parametrize(
    "track", ["spotify:episode:4rOoJ6Egrf8K2IrywzwOMk", "spotify:local:::Song:200"]
)
def test_no_heart_for_episodes_and_local_files(playing: Mac, track: str):
    playing.track = track
    playing.wait(1.1)
    assert playing.board.liked() is None
    playing.tap_heart(True)
    playing.wait(0.1)
    assert [call for call in playing.api.calls if track in call] == []


def test_no_account(mac: Mac):
    mac.player = "playing"
    mac.wait(RETRY_S + 1)
    assert mac.board.state["active"]
    assert mac.board.liked() is None
    mac.tap_heart(True)
    mac.wait(0.1)
    assert mac.api.calls == []


def test_connecting_and_disconnecting(mac: Mac):
    mac.player = "playing"
    mac.wait(1.1)
    mac.connect()
    mac.wait(1.1)
    assert mac.board.liked() is False
    mac.account.unlink()
    mac.wait(1.1)
    assert mac.board.liked() is None


def test_an_expired_login_hides_the_heart(playing: Mac):
    playing.api.refresh_token = "another"
    playing.provider.library.token = ""
    playing.track = "spotify:track:next"
    playing.wait(1.1)
    assert playing.board.liked() is None


def test_offline_asks_again_later_and_says_so_once(playing: Mac, caplog: pytest.LogCaptureFixture):
    playing.api.offline = True
    playing.track = "spotify:track:next"
    with caplog.at_level(logging.WARNING):
        playing.wait(3 * RETRY_S)
    assert playing.board.liked() is None
    assert len([r for r in caplog.records if "can't reach Spotify" in r.message]) == 1
    playing.api.offline = False
    playing.wait(RETRY_S)
    assert playing.board.liked() is False


def test_too_many_calls(playing: Mac, caplog: pytest.LogCaptureFixture):
    """Spotify said to wait an hour: no calls until then, also when the song changes. The hour
    also passes while the Mac sleeps."""
    playing.api.answer, playing.api.headers = TOO_MANY, {"Retry-After": "3600"}
    playing.track = "spotify:track:next"
    with caplog.at_level(logging.WARNING):
        playing.wait(1.1)
        calls = len(playing.api.calls)
        playing.track = "spotify:track:after"
        playing.wait(2 * RETRY_S)
    assert playing.board.liked() is None
    assert len(playing.api.calls) == calls
    (warning,) = [r.message for r in caplog.records if "429" in r.message]  # said once, with when
    assert re.fullmatch(r"Liked Songs: Spotify said 429 .*: no calls until \w+ \d\d:\d\d", warning)

    playing.api.answer, playing.api.headers = None, {}
    playing.slept += 3600
    playing.wait(RETRY_S + 1)
    assert playing.board.liked() is False


def test_a_like_that_fails_goes_back(playing: Mac):
    playing.api.offline = True
    playing.tap_heart(True)
    assert playing.board.liked() is True
    playing.wait(0.1)
    assert playing.board.liked() is False


@pytest.mark.parametrize("liked", [None, 1, "true"])
def test_ignore_invalid_likes(playing: Mac, liked):
    calls = len(playing.api.calls)
    playing.provider.on_action(playing.board, "spotify.like", {"liked": liked})
    playing.wait(0.1)
    assert playing.api.calls[calls:] == []


# --- Which players have a heart -------------------------------------------------------------------


def test_heart_is_off_by_default(playing: Mac):
    playing.provider.on_settings([{"name": "player"}, {"name": "player-2", "settings": {}}])
    playing.wait(1.1)
    assert playing.board.liked("player") is None
    assert playing.board.liked("player-2") is None


def test_only_players_with_the_heart_get_it(playing: Mac):
    playing.provider.on_settings(
        [{"name": "player"}, {"name": "player-2", "settings": {"show_like": True}}]
    )
    playing.wait(1.1)
    assert playing.board.liked("player") is None
    assert playing.board.liked("player-2") is False


def test_no_web_api_without_a_heart(mac: Mac):
    mac.provider.on_settings([{"name": "player", "settings": {"show_like": False}}])
    mac.connect()
    mac.player = "playing"
    mac.wait(2 * RETRY_S)
    assert mac.board.liked() is None
    mac.tap_heart(True)
    mac.wait(0.1)
    assert mac.api.calls == []


def test_turning_it_on_asks_again(playing: Mac):
    """What it knew may be old by then."""
    playing.provider.on_settings([{"name": "player"}])
    playing.wait(1.1)
    playing.api.liked.add(TRACK)
    playing.provider.on_settings([{"name": "player", "settings": {"show_like": True}}])
    playing.wait(0.1)
    assert playing.board.liked() is True


def test_only_a_player_with_the_heart_likes(playing: Mac):
    playing.provider.on_settings(
        [{"name": "player"}, {"name": "player-2", "settings": {"show_like": True}}]
    )
    playing.wait(1.1)
    calls = len(playing.api.calls)
    playing.tap_heart(True, widget="player")
    playing.wait(0.1)
    assert playing.api.calls[calls:] == []
    playing.tap_heart(True, widget="player-2")
    playing.wait(0.1)
    assert playing.api.liked == {TRACK}


# --- Controls on the art -------------------------------------------------------------------------


def test_art_controls(mac: Mac):
    """Each player has its own, also while nothing is loaded. They're off by default."""
    mac.connect()
    mac.provider.on_settings(
        [
            {"name": "player", "settings": {"art_controls": True}},
            {"name": "player-2", "settings": {"art_controls": "yes"}},
            {"name": "player-3"},
        ]
    )
    mac.wait(0.1)
    assert mac.board.art_controls == {"player": True, "player-2": False, "player-3": False}
    mac.provider.on_settings([{"name": "player"}])
    mac.wait(0.1)
    assert mac.board.art_controls["player"] is False
