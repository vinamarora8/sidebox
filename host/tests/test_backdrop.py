"""The backdrop: when the board gets art, and when the color."""

import json
from pathlib import Path

import pytest
from PIL import Image
from sidebox_host import backdrop as backdrops
from sidebox_host.backdrop import BACKDROP_SIDE, COLOR, Backdrop
from sidebox_host.layout import Layout
from sidebox_host.providers import Provider

PLAYER = {"type": "player", "x": 24, "y": 24, "w": 532, "h": 322}
PLAYER_2 = {**PLAYER, "name": "player-2", "y": 374}
MUTE = {"type": "mute", "x": 584, "y": 24, "w": 112, "h": 112}
COVER = Image.new("RGB", (4, 4), "orange")


class Board:
    """Stands in for Link: remembers what it was sent for the backdrop."""

    connected = True

    def __init__(self) -> None:
        self.sent: list[str] = []  # "color #07080b", or "image" with the art's color

    def send(self, topic: str, **fields) -> None:
        assert topic == "backdrop.color"
        self.sent.append(f"color {fields['color']}")

    def send_blob(self, topic: str, data: bytes, **fields) -> None:
        assert topic == "backdrop.image"
        assert fields == {"w": BACKDROP_SIDE, "h": BACKDROP_SIDE, "format": "rgb565"}
        assert len(data) == BACKDROP_SIDE * BACKDROP_SIDE * 2
        self.sent.append("image")


class Music(Provider):
    name = "music"
    widgets = ("player",)

    def __init__(self) -> None:
        self.cover: Image.Image | None = COVER

    @property
    def artwork(self) -> Image.Image | None:
        return self.cover


class Volume(Provider):
    name = "volume"
    widgets = ("mute",)


class Helper:
    """What the helper's main loop does with the backdrop, with a layout file of its own."""

    def __init__(self, file: Path, providers: list[Provider]) -> None:
        self.file = file
        self.providers = providers
        self.board = Board()
        self.backdrop = Backdrop()
        self.save(PLAYER, MUTE)
        self.layout = Layout(file)

    def save(self, *widgets: dict, **fields) -> None:
        self.file.write_text(json.dumps({"widgets": widgets, **fields}))

    def update(self, *widgets: dict) -> list[str]:
        """What the board gets on the next turn of the loop, after the file has these widgets."""
        self.board.sent.clear()
        if widgets:
            self.save(*widgets)
        self.layout.reload()
        self.backdrop.update(self.board, self.layout, self.providers)
        return self.board.sent


@pytest.fixture
def music() -> Music:
    return Music()


@pytest.fixture
def helper(tmp_path: Path, music: Music) -> Helper:
    return Helper(tmp_path / "layout.json", [Volume(), music])


def test_art_while_its_widget_is_there(helper: Helper):
    assert helper.update() == ["image"]
    assert helper.update() == []  # nothing changed


def test_color_without_its_widget(helper: Helper, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(backdrops, "blurred", lambda cover: pytest.fail("rendered for nothing"))
    assert helper.update(MUTE) == [f"color {COLOR}"]
    assert helper.update(MUTE) == []


def test_removing_one_of_two_keeps_the_art(helper: Helper):
    helper.update(PLAYER, PLAYER_2, MUTE)
    assert helper.update(PLAYER_2, MUTE) == []


def test_removing_the_last_one_brings_the_color_back_right_away(helper: Helper):
    helper.update(PLAYER, PLAYER_2, MUTE)
    helper.update(PLAYER_2, MUTE)
    assert helper.update(MUTE) == [f"color {COLOR}"]
    assert helper.update(PLAYER, MUTE) == ["image"]


def test_without_art_the_color(helper: Helper, music: Music):
    helper.update()
    music.cover = None
    assert helper.update() == [f"color {COLOR}"]
    music.cover = COVER
    assert helper.update() == ["image"]


def test_new_art(helper: Helper, music: Music):
    helper.update()
    music.cover = Image.new("RGB", (4, 4), "blue")
    assert helper.update() == ["image"]


def test_sent_again_when_the_board_connects(helper: Helper):
    helper.update()
    helper.backdrop.on_connect()
    assert helper.update() == ["image"]


def test_waits_for_the_board(helper: Helper):
    helper.board.connected = False
    assert helper.update() == []
    helper.board.connected = True
    assert helper.update() == ["image"]


def test_the_first_provider_with_art_wins(tmp_path: Path, music: Music):
    other = Music()
    other.cover = Image.new("RGB", (4, 4), "blue")
    helper = Helper(tmp_path / "layout.json", [Volume(), music, other])
    helper.update()
    assert helper.backdrop.shown is COVER
    music.cover = None
    helper.update()
    assert helper.backdrop.shown is other.cover


def test_turn_artwork_off_and_back_on(
    helper: Helper, music: Music, monkeypatch: pytest.MonkeyPatch
):
    assert helper.update() == ["image"]
    helper.save(PLAYER, background={"artwork": False})
    with monkeypatch.context() as patch:
        patch.setattr(backdrops, "blurred", lambda cover: pytest.fail("artwork is off"))
        assert helper.update() == [f"color {COLOR}"]
        music.cover = Image.new("RGB", (4, 4), "blue")
        assert helper.update() == []
        helper.backdrop.on_connect()
        assert helper.update() == [f"color {COLOR}"]
    helper.save(PLAYER, background={"artwork": True})
    assert helper.update() == ["image"]
    assert helper.backdrop.shown is music.cover


def test_color_changes_and_reconnects(helper: Helper):
    helper.save(MUTE, background={"color": "#203348"})
    assert helper.update() == ["color #203348"]
    helper.save(PLAYER, background={"color": "#203348", "artwork": False})
    assert helper.update() == []  # equal colors in two different layouts
    helper.save(PLAYER, background={"color": "#aa0088", "artwork": False})
    assert helper.update() == ["color #aa0088"]
    helper.backdrop.on_connect()
    assert helper.update() == ["color #aa0088"]


def test_color_waits_for_the_cover_to_go_away(helper: Helper, music: Music):
    assert helper.update() == ["image"]
    helper.save(PLAYER, background={"color": "#aa0088"})
    assert helper.update() == []
    music.cover = None
    assert helper.update() == ["color #aa0088"]
    music.cover = COVER
    assert helper.update() == ["image"]
    helper.save(MUTE, background={"color": "#aa0088"})
    assert helper.update() == ["color #aa0088"]
