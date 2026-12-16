"""The Spotify provider with nothing loaded: what the board is told, and how play opens Spotify."""

import pytest
from sidebox_host.applescript import compile_script
from sidebox_host.providers import spotify
from sidebox_host.providers.spotify import NOT_AUTHORIZED, OPEN_TIMEOUT_S, Spotify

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
        self.opened = 0  # how often it was
        self.provider = Spotify()
        self.board = Board()
        monkeypatch.setattr(spotify.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(spotify.subprocess, "Popen", self.open)
        monkeypatch.setattr(self.provider, "run", self.run)
        monkeypatch.setattr(self.provider, "tell", self.tell)
        monkeypatch.setattr(self.provider, "fetch_cover", lambda url: url)
        monkeypatch.setattr(spotify.artwork, "art", lambda cover: b"")
        monkeypatch.setattr(spotify.artwork, "backdrop", lambda cover: b"")
        self.provider.on_connect(self.board)

    def open(self, command: list[str]) -> None:
        self.opened += 1

    def run(self, script) -> list[str] | None:
        if self.player is None:
            return None
        if script is self.provider.poll_script:
            return [self.player, "84000", "id"]
        return ["id", "Low Tide", "Marlowe Park", "221000", "https://cover"]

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


def test_art_is_sent_again_after_nothing_was_loaded(mac: Mac):
    mac.player = "playing"
    mac.wait(3)
    assert mac.board.images == ["spotify.art", "spotify.backdrop"]
    mac.player = None
    mac.wait(1.1)
    mac.player = "playing"
    mac.wait(1.1)
    assert mac.board.images == ["spotify.art", "spotify.backdrop"] * 2


def test_art_is_sent_again_when_the_player_is_added(mac: Mac):
    mac.player = "playing"
    mac.wait(3)
    mac.provider.on_connect(mac.board)
    mac.wait(3)
    assert mac.board.images == ["spotify.art", "spotify.backdrop"] * 2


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
