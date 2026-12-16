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
    """Slack's own file, and the provider that looks at it."""

    def __init__(self, file: Path) -> None:
        self.file = file
        self.provider = Slack(file)
        self.now = 0.0

    def save(self, *workspaces: dict) -> None:
        self.write({"workspaces": {each["id"]: each for each in workspaces}, "other": [1]})

    def write(self, content: object) -> None:
        self.file.write_text(json.dumps(content))

    def poll(self) -> list[dict]:
        """What the menu offers after the next look at the file."""
        self.now += POLL_S
        self.provider.tick(None, self.now)
        return self.provider.choices["slack"]["workspace"]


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
    """No workspaces then, and the log says so once."""
    slack_file.save(ROBOTS)
    slack_file.poll()
    slack_file.write(content)
    for _ in range(3):
        assert slack_file.poll() == []
    assert len(caplog.records) == 1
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
