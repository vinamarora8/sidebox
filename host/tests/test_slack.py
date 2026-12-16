import json
from pathlib import Path

import pytest
from sidebox_host.providers import slack
from sidebox_host.providers.slack import Slack, StateError, Workspace, parse_state

LAB, CLUB = Workspace("T1", "Lab", 61), Workspace("T2", "Café club", 2)
NOTHING = {"top_left": None, "top_right": None, "bottom_left": None, "bottom_right": None}


def state(*workspaces: Workspace) -> dict:
    """What we use of Slack's file, and some of the rest."""
    return {
        "settings": {"zoomLevel": 0},
        "workspaces": {
            w.id: {"id": w.id, "name": w.name, "order": order, "domain": "x"}
            for order, w in enumerate(workspaces)
        },
        "webapp": {
            "teams": {
                w.id: {"unreads": {"showBullet": True, "unreadHighlights": w.unread, "unreads": 1}}
                for w in workspaces
            }
        },
    }


def parse(content: dict) -> list[Workspace]:
    return parse_state(json.dumps(content).encode())


def test_workspaces_in_slacks_order():
    content = state(CLUB, LAB)
    content["workspaces"] = dict(reversed(content["workspaces"].items()))
    assert parse(content) == [CLUB, LAB]
    assert parse(state()) == []


def test_workspaces_that_are_new_or_gone():
    content = state(LAB, CLUB)
    del content["workspaces"]["T1"]  # you left it, and Slack still has its count
    content["workspaces"]["T3"] = {"id": "T3", "name": "New", "order": 5}
    content["webapp"]["teams"]["T3"] = {}
    assert parse(content) == [CLUB, Workspace("T3", "New", 0)]


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"[]",
        b"{}",
        b'{"webapp": null, "workspaces": {}}',
        json.dumps(state(LAB)).replace("unreadHighlights", "renamed").encode(),
        json.dumps(state(LAB)).replace("unreads", "renamed").encode(),
        json.dumps(state(LAB)).replace('"order"', '"renamed"').encode(),
    ],
)
def test_file_that_isnt_what_we_expect(content):
    with pytest.raises(StateError):
        parse_state(content)


class Board:
    """Stands in for Link: remembers what it was sent."""

    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send(self, topic: str, **fields) -> None:
        assert topic == "slack.unread"
        self.sent.append(fields)


class Mac:
    """A provider with a file from Slack, and the board that it talks to."""

    def __init__(self, file: Path) -> None:
        self.file = file
        self.running = True
        self.provider, self.board = Slack(file), Board()
        self.now = 0.0

    def write(self, *workspaces: Workspace) -> None:
        self.file.write_text(json.dumps(state(*workspaces)))

    def shows(self, **settings) -> dict:
        """What the board shows a bit later, with these settings: only the corners with a badge."""
        self.provider.on_settings([{"settings": settings}] if settings else [{}])
        self.now += slack.POLL_S
        self.provider.tick(self.board, self.now)
        last = self.board.sent[-1]
        assert last.keys() == NOTHING.keys()
        return {corner: count for corner, count in last.items() if count is not None}


@pytest.fixture
def mac(tmp_path: Path, monkeypatch) -> Mac:
    mac = Mac(tmp_path / "root-state.json")
    monkeypatch.setattr(slack, "is_running", lambda: mac.running)
    mac.write(LAB, CLUB)
    return mac


def test_what_each_corner_counts(mac):
    assert mac.shows() == {"top_right": 63}  # by default: everything
    assert mac.shows(top_right="T2") == {"top_right": 2}
    assert mac.shows(top_left="T1", bottom_left="T2", bottom_right="all") == {
        "top_left": 61,
        "top_right": 63,
        "bottom_left": 2,
        "bottom_right": 63,
    }
    assert mac.shows(top_right="off") == {}


@pytest.mark.parametrize("setting", ["T9", "", None, 5, True, ["T1"], {}])
def test_setting_that_isnt_a_workspace(mac, setting):
    assert mac.shows(top_right=setting) == {}


def test_not_in_the_layout(mac):
    mac.provider.on_settings([])
    mac.provider.tick(mac.board, 1)
    assert mac.board.sent == [NOTHING | {"top_right": 63}]


def test_only_sends_what_is_new(mac):
    mac.provider.on_connect(mac.board)  # before it knows anything
    for _ in range(3):
        mac.shows()
    mac.write(LAB, Workspace("T2", "Café club", 0))
    for _ in range(3):
        mac.shows()
    assert [sent["top_right"] for sent in mac.board.sent] == [None, 63, 61]


def test_no_numbers_while_slack_isnt_running(mac):
    assert mac.shows() == {"top_right": 63}
    mac.running = False
    assert mac.shows() == {}
    assert len(mac.provider.choices["slack"]) == 2
    mac.running = True
    assert mac.shows() == {"top_right": 63}


def test_file_that_breaks_and_comes_back(mac, caplog):
    assert mac.shows() == {"top_right": 63}
    mac.file.write_text("{")
    assert mac.shows() == {}
    assert mac.shows() == {}
    assert len(caplog.records) == 1  # it says so once
    assert len(mac.provider.choices["slack"]) == 2  # the app still has them
    mac.write(CLUB)
    assert mac.shows() == {"top_right": 2}


def test_no_slack_on_this_mac(mac, caplog):
    mac.file.unlink()
    assert mac.shows() == {}
    assert mac.provider.choices == {"slack": []}
    assert not caplog.records


def test_choices(mac):
    mac.shows()
    assert mac.provider.choices == {
        "slack": [{"value": "T1", "label": "Lab"}, {"value": "T2", "label": "Café club"}]
    }
