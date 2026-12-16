import json
from pathlib import Path

import pytest
from sidebox_host.providers import slack
from sidebox_host.providers.slack import POLL_S, Slack

JUST_SLACK = ["/usr/bin/open", "-b", "com.tinyspeck.slackmacgap"]


@pytest.fixture(autouse=True)
def opened(monkeypatch) -> list[list[str]]:
    """The commands that would have run. For every test, so that none of them really opens Slack."""
    commands: list[list[str]] = []
    monkeypatch.setattr(slack.subprocess, "Popen", commands.append)
    return commands


def button(name: str, **settings) -> dict:
    return {"type": "slack", "name": name, "settings": settings}


def tap(provider: Slack, **widget: str) -> None:
    provider.on_action(None, "slack.open", {"action": "slack.open", **widget})


def test_each_button_opens_its_own_workspace(opened):
    provider = Slack()
    provider.on_settings([button("slack", workspace="T0123ABCD"), button("lab", workspace="T9")])
    tap(provider, widget="lab")
    tap(provider, widget="slack")
    assert opened == [
        ["/usr/bin/open", "slack://open?team=T9"],
        ["/usr/bin/open", "slack://open?team=T0123ABCD"],
    ]


@pytest.mark.parametrize("widget", [{"type": "slack", "name": "slack"}, button("slack")])
def test_without_a_workspace(opened, caplog, widget):
    provider = Slack()
    provider.on_settings([widget])
    tap(provider, widget="slack")
    assert opened == [JUST_SLACK]
    assert not [record for record in caplog.records if record.levelname == "WARNING"]


@pytest.mark.parametrize(
    "workspace",
    ["", "T", "my team", "E0123ABCD", "t0123abcd", "T0123&x=1", "T0123\n", "T012É", 123, ["T1"]],
)
def test_not_a_workspace_id(opened, caplog, workspace):
    provider = Slack()
    provider.on_settings([button("slack", workspace=workspace)])
    tap(provider, widget="slack")
    assert opened == [JUST_SLACK]
    assert "not the id of a Slack workspace" in caplog.text


@pytest.mark.parametrize("widget", [{"widget": "slack-2"}, {}])
def test_button_that_is_not_in_the_layout(opened, widget):
    """It just left, or the firmware is too old to say which one it was."""
    provider = Slack()
    provider.on_settings([button("slack-2", workspace="T0123ABCD")])
    provider.on_settings([button("slack", workspace="T0123ABCD")])
    tap(provider, **widget)
    assert opened == [JUST_SLACK]


def test_changed_workspace(opened):
    provider = Slack()
    provider.on_settings([button("slack", workspace="T1")])
    provider.on_settings([button("slack", workspace="T2")])
    tap(provider, widget="slack")
    assert opened == [["/usr/bin/open", "slack://open?team=T2"]]


def test_unknown_action(opened):
    Slack().on_action(None, "slack.close", {"action": "slack.close", "widget": "slack"})
    assert opened == []


# --- The workspaces to choose from --------------------------------------------------------------


def workspace(id: str, name: str, order: int) -> dict:
    return {"id": id, "name": name, "domain": name.lower().replace(" ", "-"), "order": order}


ROBOTS, BAKERY = workspace("T2", "Robot Club", 0), workspace("T1", "Bäckerei", 1)
CHOICES = [{"value": "T2", "label": "Robot Club"}, {"value": "T1", "label": "Bäckerei"}]


class SlackFile:
    """Slack's own file, the provider that looks at it, and the board that it sends to."""

    def __init__(self, file: Path) -> None:
        self.file = file
        self.provider = Slack(file)
        self.sent: list[tuple[str, int | None]] = []  # which button got which number
        self.now = 0.0

    def save(self, *workspaces: dict, **unread: int) -> None:
        """Signed in to these, with so many unread in each: 0 unless it's in `unread`, by id."""
        counts = {each["id"]: 0 for each in workspaces} | unread
        teams = {id: {"unreads": {"unreadHighlights": count}} for id, count in counts.items()}
        self.write(
            {
                "workspaces": {each["id"]: each for each in workspaces},
                "webapp": {"teams": teams},
                "other": [1],
            }
        )

    def write(self, content: object) -> None:
        self.file.write_text(json.dumps(content))

    def send(self, topic: str, widget: str, count: int | None) -> None:
        """Stands in for Link."""
        assert topic == "slack.unread"
        self.sent.append((widget, count))

    def poll(self) -> list[dict]:
        """What the menu offers after the next look at the file."""
        self.now += POLL_S
        self.provider.tick(self, self.now)
        return self.provider.choices["slack"]["workspace"]

    def badges(self) -> list[tuple[str, int | None]]:
        """What the buttons get after the next look at the file."""
        self.sent = []
        self.poll()
        return self.sent


@pytest.fixture(autouse=True)
def running(monkeypatch) -> list[bool]:
    """Whether Slack is running, as its only item. For every test, so that none asks this Mac."""
    running = [True]
    monkeypatch.setattr(slack, "is_running", lambda: running[0])
    return running


@pytest.fixture
def slack_file(tmp_path: Path) -> SlackFile:
    return SlackFile(tmp_path / "root-state.json")


def test_workspaces_in_slacks_order(slack_file, caplog):
    slack_file.save(BAKERY, ROBOTS)
    assert slack_file.poll() == CHOICES
    slack_file.save(BAKERY)
    assert slack_file.poll() == CHOICES[1:]
    slack_file.save()  # signed out of all of them
    assert slack_file.poll() == []
    assert caplog.records == []


def test_only_workspaces_that_a_tap_opens(slack_file, opened):
    slack_file.save(workspace("E1", "A whole company", 0), ROBOTS, workspace("T3&x=1", "Odd", 2))
    offered = slack_file.poll()
    assert offered == CHOICES[:1]
    slack_file.provider.on_settings([button("slack", workspace=offered[0]["value"])])
    tap(slack_file.provider, widget="slack")
    assert opened == [["/usr/bin/open", "slack://open?team=T2"]]


@pytest.mark.parametrize(
    "content",
    [
        [],
        {},
        {"workspaces": [ROBOTS]},
        {"workspaces": {"T2": None}},
        {"workspaces": {"T2": {"id": "T2", "order": 0}}},
        {"workspaces": {"T1": BAKERY, "T2": ROBOTS | {"order": "first"}}},
        {"workspaces": {"T2": ROBOTS | {"id": 2}}},
    ],
)
def test_slacks_file_is_not_what_we_expect(slack_file, caplog, content):
    """No workspaces and no numbers then, and the log says each once."""
    slack_file.save(ROBOTS)
    slack_file.poll()
    for _ in range(3):
        slack_file.write(content)
        assert slack_file.poll() == []
    messages = [record.getMessage() for record in caplog.records]
    assert len(messages) == len(set(messages))
    assert sum("no workspaces to choose from" in message for message in messages) == 1
    slack_file.save(ROBOTS)
    assert slack_file.poll() == CHOICES[:1]


def test_slacks_file_is_missing(slack_file, caplog):
    for _ in range(3):
        assert slack_file.poll() == []
    assert len(caplog.records) == 1
    assert "No such file" in caplog.text


@pytest.mark.parametrize("content", [b"", b'{"workspaces": {"T2": {"name": "Robot', b"Robot \xff"])
def test_what_is_in_slacks_file_stays_out_of_the_log(slack_file, caplog, content):
    slack_file.file.write_bytes(content)
    assert slack_file.poll() == []
    assert len(caplog.records) == 1
    assert "Robot" not in caplog.text


# --- How many are unread ------------------------------------------------------------------------

ALL, CLUB = button("slack"), button("club", workspace="T2")


def test_each_button_counts_its_own_workspace(slack_file, caplog):
    slack_file.provider.on_settings([ALL, CLUB, button("bakery", workspace="T1")])
    slack_file.save(ROBOTS, BAKERY, T2=3, T1=1)
    assert slack_file.badges() == [("slack", 4), ("club", 3), ("bakery", 1)]
    assert slack_file.badges() == []
    slack_file.save(ROBOTS, BAKERY, T2=3, T1=0)  # read it
    assert slack_file.badges() == [("slack", 3), ("bakery", 0)]
    assert caplog.records == []


def test_all_is_also_what_the_menu_leaves_out(slack_file):
    """Like Slack's Dock icon. But not what you've left, which stays in the file."""
    slack_file.provider.on_settings([ALL])
    slack_file.save(ROBOTS, workspace("E1", "A whole company", 1), T2=3, E1=10, T7=100)
    assert slack_file.badges() == [("slack", 13)]


@pytest.mark.parametrize("workspace", ["T7", "T9", "", 2, ["T2"]])
def test_workspace_that_is_not_in_the_file(slack_file, workspace):
    """You left it, or it was never one."""
    slack_file.provider.on_settings([button("slack", workspace=workspace)])
    slack_file.save(ROBOTS, T2=3, T7=100)
    assert slack_file.badges() == [("slack", None)]


def test_new_workspace_without_a_number_yet(slack_file, caplog):
    slack_file.provider.on_settings([ALL, CLUB, button("bakery", workspace="T1")])
    slack_file.write(
        {
            "workspaces": {"T1": BAKERY, "T2": ROBOTS},
            "webapp": {"teams": {"T1": {}, "T2": {"unreads": {"unreadHighlights": 3}}}},
        }
    )
    assert slack_file.badges() == [("slack", 3), ("club", 3), ("bakery", None)]
    assert caplog.records == []


def test_another_workspace_is_chosen(slack_file):
    slack_file.save(ROBOTS, BAKERY, T2=3, T1=1)
    slack_file.provider.on_settings([CLUB])
    slack_file.poll()
    slack_file.provider.on_settings([button("club", workspace="T1")])
    slack_file.sent = []
    slack_file.provider.tick(slack_file, slack_file.now)  # without waiting for the next look
    assert slack_file.sent == [("club", 1)]


def test_slack_quits_and_starts(slack_file, running):
    """Its file still has the last numbers then, and the menu keeps its workspaces."""
    slack_file.provider.on_settings([ALL, CLUB])
    slack_file.save(ROBOTS, T2=3)
    slack_file.poll()
    running[0] = False
    assert slack_file.badges() == [("slack", None), ("club", None)]
    assert slack_file.poll() == CHOICES[:1]
    running[0] = True
    assert slack_file.badges() == [("slack", 3), ("club", 3)]


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"webapp": []},
        {"webapp": {"teams": {}}},
        {"webapp": {"teams": {"T2": {}}}},
        {"webapp": {"teams": {"T2": {"unreads": 3}}}},
        {"webapp": {"teams": {"T2": {"unreads": {}}}}},
        {"webapp": {"teams": {"T2": {"unreads": {"unreadHighlights": "Robot"}}}}},
        {"webapp": {"teams": {"T2": {"unreads": {"unreadHighlights": None}}}}},
        {"webapp": {"teams": {"T2": {"unreads": {"unreadHighlights": -1}}}}},
    ],
)
def test_numbers_are_not_what_we_expect(slack_file, caplog, fields):
    """No badge then, and the log says so once. The menu doesn't need them."""
    slack_file.provider.on_settings([ALL])
    slack_file.save(ROBOTS, T2=3)
    slack_file.poll()
    slack_file.write({"workspaces": {"T2": ROBOTS}} | fields)
    assert slack_file.badges() == [("slack", None)]
    for _ in range(2):
        slack_file.write({"workspaces": {"T2": ROBOTS}} | fields)
        assert slack_file.poll() == CHOICES[:1]
    assert len(caplog.records) == 1
    assert "Robot" not in caplog.text
    slack_file.save(ROBOTS, T2=3)
    assert slack_file.badges() == [("slack", 3)]


def test_missing_file_has_no_numbers(slack_file):
    slack_file.provider.on_settings([ALL])
    slack_file.save(ROBOTS, T2=3)
    slack_file.poll()
    slack_file.file.unlink()
    assert slack_file.badges() == [("slack", None)]


def test_signed_out_of_all_workspaces(slack_file, caplog):
    slack_file.provider.on_settings([ALL])
    slack_file.save()
    assert slack_file.badges() == [("slack", 0)]
    assert caplog.records == []


def test_reads_the_file_only_when_it_changed(slack_file, monkeypatch):
    reads = []
    read_bytes = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda file: reads.append(1) or read_bytes(file))
    slack_file.save(ROBOTS)
    for _ in range(3):
        slack_file.poll()
    assert len(reads) == 1
    slack_file.save(ROBOTS, T2=1)
    slack_file.poll()
    assert len(reads) == 2


def test_reconnecting_sends_everything_again(slack_file):
    """Also that we don't know: the board may still show an old number."""
    slack_file.provider.on_settings([ALL, button("gone", workspace="T9")])
    slack_file.save(ROBOTS, T2=3)
    assert slack_file.badges() == [("slack", 3), ("gone", None)]
    slack_file.sent = []
    slack_file.provider.on_connect(slack_file)
    assert slack_file.sent == [("slack", 3), ("gone", None)]


def test_new_button_with_the_name_of_one_that_left(slack_file):
    """It's empty, even if it should show just what the old one did."""
    slack_file.save(ROBOTS, T2=3)
    slack_file.provider.on_settings([ALL, CLUB])
    slack_file.poll()
    slack_file.provider.on_settings([ALL])
    slack_file.provider.on_settings([ALL, CLUB])
    assert slack_file.badges() == [("club", 3)]
