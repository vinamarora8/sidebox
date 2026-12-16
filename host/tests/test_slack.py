import pytest
from sidebox_host.providers import slack
from sidebox_host.providers.slack import Slack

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
