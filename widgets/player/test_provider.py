"""The Spotify provider: playback controls, opening Spotify and what the board is told."""

import pytest
from sidebox_host.applescript import compile_script

from widgets.player import provider as spotify
from widgets.player.provider import NOT_AUTHORIZED, OPEN_TIMEOUT_S, Spotify

EMPTY = {"active": False, "opening": False, "denied": False}
OPENING = {"active": False, "opening": True, "denied": False}
DENIED = {"active": False, "opening": False, "denied": True}


class Board:
    """Stands in for Link: remembers the latest state and which images it was sent."""

    connected = True

    def __init__(self) -> None:
        self.state: dict = {}
        self.images: list[str] = []

    def send(self, topic: str, **fields) -> None:
        assert topic == "spotify.state"
        self.state = fields

    def send_blob(self, topic: str, data: bytes, **fields) -> None:
        self.images.append(topic)


class Mac:
    """A Mac with Spotify on it, and the provider running like in the helper's main loop."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.now = 100.0
        self.player: str | None = None  # Spotify's player state, None: nothing loaded
        self.loads = True  # whether Spotify loads the last song once it's open
        self.art_url = "https://cover"  # of the loaded track, "" while Spotify has none
        self.covers = {"https://cover": "cover"}  # what can be fetched
        self.opened = 0  # how often it was
        self.provider = Spotify()
        self.board = Board()
        monkeypatch.setattr(spotify.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(spotify.subprocess, "Popen", self.open)
        monkeypatch.setattr(self.provider, "run", self.run)
        monkeypatch.setattr(self.provider, "tell", self.tell)
        monkeypatch.setattr(self.provider, "fetch_cover", self.covers.get)
        monkeypatch.setattr(spotify, "art", lambda cover: b"")
        self.provider.on_connect(self.board)

    def open(self, command: list[str]) -> None:
        self.opened += 1

    def run(self, script) -> list[str] | None:
        if self.player is None:
            return None
        if script is self.provider.poll_script:
            return [self.player, "84000", "id"]
        return ["id", "Low Tide", "Marlowe Park", "221000", self.art_url]

    def tell(self, script) -> None:
        if self.player is None:
            return  # too early: Spotify ignores it
        if script is self.provider.play_script:
            self.player = "playing"
        elif script is self.provider.pause_script:
            self.player = "paused"

    def tap_play(self) -> None:
        self.provider.on_action(self.board, "spotify.play_pause", {})

    def wait(self, seconds: float) -> None:
        end = self.now + seconds
        while self.now < end:
            self.now += 0.02
            self.provider.tick(self.board, self.now)


@pytest.fixture
def mac(monkeypatch: pytest.MonkeyPatch) -> Mac:
    return Mac(monkeypatch)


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
