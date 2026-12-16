import json
from concurrent.futures import wait
from pathlib import Path
from threading import Event

import pytest
from sidebox_host import slack_icons
from sidebox_host.providers import slack
from sidebox_host.providers.slack import POLL_S, Slack
from sidebox_host.slack_icons import RETRY_S, Icon, IconError

JUST_SLACK = ["/usr/bin/open", "-b", "com.tinyspeck.slackmacgap"]


@pytest.fixture(autouse=True)
def opened(monkeypatch) -> list[list[str]]:
    """The commands that would have run. For every test, so that none of them really opens Slack."""
    commands: list[list[str]] = []
    monkeypatch.setattr(slack.subprocess, "Popen", commands.append)
    return commands


@pytest.fixture(autouse=True)
def online(monkeypatch) -> dict[str, Icon]:
    """The icons there are, by their link. For every test, so that none of them goes online."""
    icons = {
        icon_link("T1"): Icon(b"bread on white", b"bread"),
        icon_link("T2"): Icon(b"robot on white", b"robot"),
    }

    def fetch(link: str) -> Icon:
        if link not in icons:
            raise IconError("not there")
        return icons[link]

    monkeypatch.setattr(slack_icons, "fetch_icon", fetch)
    monkeypatch.setattr(slack, "with_slack_mark", lambda icon: b"marked " + icon)
    monkeypatch.setattr(slack, "icon_url", lambda icon: f"url of {icon.decode()}")
    return icons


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
    return {
        "id": id,
        "name": name,
        "domain": name.lower().replace(" ", "-"),
        "order": order,
        "icon": {"image_68": icon_link(id), "image_88": "https://a.slack-edge.com/bigger.png"},
    }


def icon_link(id: str) -> str:
    return f"https://a.slack-edge.com/{id}_68.png"


ROBOTS, BAKERY = workspace("T2", "Robot Club", 0), workspace("T1", "Bäckerei", 1)
CHOICES = [{"value": "T2", "label": "Robot Club"}, {"value": "T1", "label": "Bäckerei"}]


class SlackFile:
    """Slack's own file, the provider that looks at it, and the board that it sends to."""

    def __init__(self, file: Path) -> None:
        self.file = file
        self.provider = Slack(file, images=file.with_name("images"))
        self.provider.images.convert = lambda content: content
        self.sent: list[tuple[str, int | None]] = []  # which button got which number
        self.sent_icons: list[tuple[str, bytes | None]] = []  # and which icon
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

    def save_image(self, name: str, content: bytes) -> None:
        self.provider.images.folder.mkdir(exist_ok=True)
        (self.provider.images.folder / name).write_bytes(content)

    def write(self, content: object) -> None:
        self.file.write_text(json.dumps(content))

    def send(self, topic: str, widget: str, **fields) -> None:
        """Stands in for Link."""
        if topic == "slack.icon":
            assert fields == {}
            self.sent_icons.append((widget, None))
            return
        assert topic == "slack.unread"
        self.sent.append((widget, fields["count"]))

    def send_blob(self, topic: str, data: bytes, widget: str, **fields) -> None:
        assert topic == "slack.icon"
        assert fields == {"w": 68, "h": 68, "format": "rgb565a8"}
        assert data.startswith(b"marked ")  # every icon has the small logo
        self.sent_icons.append((widget, data.removeprefix(b"marked ")))

    def poll(self) -> list[dict]:
        """What the menu offers after the next look at the file."""
        self.now += POLL_S
        self.provider.tick(self, self.now)
        return [{key: each[key] for key in ("value", "label")} for each in self.offered]

    @property
    def offered(self) -> list[dict]:
        """The same, with what else the Mac app gets about each."""
        return self.provider.choices["slack"]["workspace"]

    def badges(self) -> list[tuple[str, int | None]]:
        """What the buttons get after the next look at the file."""
        self.sent = []
        self.poll()
        return self.sent

    def icons(self) -> list[tuple[str, bytes | None]]:
        """The icons that the buttons get after the next look at the file, and the downloads."""
        self.sent_icons = []
        self.poll()
        wait(self.provider.icons.fetches.values())
        self.provider.tick(self, self.now)
        return self.sent_icons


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


# --- The workspaces' icons ----------------------------------------------------------------------

BAKERS = button("bakery", workspace="T1")


@pytest.fixture
def icons(slack_file) -> SlackFile:
    """Slack's file, with the two workspaces whose icons are `online`."""
    slack_file.save(ROBOTS, BAKERY)
    return slack_file


def test_each_button_gets_the_icon_of_its_workspace(icons, caplog):
    """The ones that have one first get none, since it's still being downloaded."""
    icons.provider.on_settings([ALL, CLUB, BAKERS])
    assert icons.icons() == [
        ("slack", None),
        ("club", None),
        ("bakery", None),
        ("club", b"robot"),
        ("bakery", b"bread"),
    ]
    assert icons.icons() == []
    assert caplog.records == []


def test_no_downloads_without_a_button(icons):
    icons.icons()
    assert icons.offered == CHOICES
    assert icons.provider.icons.get(icon_link("T1")) is None


def test_app_gets_the_icons_of_all_workspaces(icons, online):
    """Also of one that no button has yet, since it can be chosen next."""
    online[icon_link("T1")] = Icon(b"bread", b"bread")  # there's no white around this one
    icons.provider.on_settings([CLUB])
    icons.icons()
    club, bakery = CHOICES
    assert icons.offered == [
        club | {"icon": "url of robot", "icon_with_white": "url of robot on white"},
        bakery | {"icon": "url of bread"},
    ]


def test_download_does_not_hold_up_the_helper(icons, monkeypatch):
    started, finish = Event(), Event()

    def fetch(link: str) -> Icon:
        started.set()
        assert finish.wait(5)
        return Icon(b"robot on white", b"robot")

    monkeypatch.setattr(slack_icons, "fetch_icon", fetch)
    icons.provider.on_settings([CLUB])
    icons.poll()
    assert started.wait(5)
    icons.poll()
    assert icons.sent_icons == [("club", None)]
    assert icons.sent == [("club", 0)]
    finish.set()
    assert icons.icons() == [("club", b"robot")]


def test_button_follows_its_workspace(icons):
    icons.provider.on_settings([CLUB, BAKERS])
    icons.icons()
    icons.provider.on_settings([button("club", workspace="T1"), button("bakery")])
    assert icons.icons() == [("club", b"bread"), ("bakery", None)]


@pytest.mark.parametrize("workspace", ["T9", "", 2, ["T2"]])
def test_workspace_without_an_icon(icons, caplog, workspace):
    icons.provider.on_settings([button("slack", workspace=workspace)])
    assert icons.icons() == [("slack", None)]
    assert caplog.records == []


def test_new_button_gets_its_icon_right_away(icons):
    icons.provider.on_settings([CLUB])
    icons.icons()
    icons.sent_icons = []
    icons.provider.on_settings([CLUB, button("club-2", workspace="T2")])
    icons.provider.on_connect(icons)  # the helper calls it when a button is added
    assert icons.sent_icons == [("club", b"robot"), ("club-2", b"robot")]


def test_new_button_with_the_name_of_one_that_left_gets_its_icon(icons):
    icons.provider.on_settings([ALL, CLUB])
    icons.icons()
    icons.provider.on_settings([ALL])
    icons.provider.on_settings([ALL, CLUB])
    assert icons.icons() == [("club", b"robot")]


def test_icon_that_cannot_be_downloaded(icons, online, caplog):
    robot = online.pop(icon_link("T2"))
    icons.provider.on_settings([CLUB, BAKERS])
    assert icons.icons() == [("club", None), ("bakery", None), ("bakery", b"bread")]
    online[icon_link("T2")] = robot
    icons.now += RETRY_S
    assert icons.icons() == [("club", robot.without_white)]
    assert len(caplog.records) == 1


def test_white_around_an_icon_can_stay(icons):
    icons.provider.on_settings([CLUB, button("white", workspace="T2", remove_white=False)])
    assert icons.icons()[2:] == [("club", b"robot"), ("white", b"robot on white")]
    icons.provider.on_settings(
        [button("club", workspace="T2", remove_white=False), CLUB | {"name": "white"}]
    )
    assert icons.icons() == [("club", b"robot on white"), ("white", b"robot")]


def test_own_image_takes_the_place_of_the_icon(icons, online):
    icons.save_image("cat.png", b"cat")
    icons.provider.on_settings([button("club", workspace="T2", image="cat.png")])
    assert icons.icons() == [("club", b"cat")]
    icons.provider.on_settings([CLUB])
    assert icons.icons() == [("club", b"robot")]


def test_own_image_without_a_workspace(icons):
    icons.save_image("cat.png", b"cat")
    icons.provider.on_settings([button("slack", image="cat.png"), button("other")])
    assert icons.icons() == [("slack", b"cat"), ("other", None)]


def test_own_image_that_is_missing(icons, caplog):
    """The button shows what it would without one, until it's there."""
    icons.provider.on_settings([button("club", workspace="T2", image="cat.png")])
    assert icons.icons() == [("club", None), ("club", b"robot")]
    assert "cat.png" in caplog.text
    icons.save_image("cat.png", b"cat")
    assert icons.icons() == [("club", b"cat")]


@pytest.mark.parametrize("value", [True, None, 0, "no"])
def test_white_is_removed_unless_its_false(icons, value):
    icons.provider.on_settings([button("club", workspace="T2", remove_white=value)])
    assert icons.icons()[-1] == ("club", b"robot")


@pytest.mark.parametrize("icon", [None, 1, {}, {"image_68": None}, {"image_68": ["Robot"]}])
def test_icons_are_not_what_we_expect(icons, caplog, icon):
    """Slack's logo then, and the log says so once. The menu and the numbers don't need them."""
    icons.provider.on_settings([CLUB])
    icons.icons()
    for unread in range(3):
        icons.save(ROBOTS | {"icon": icon}, T2=unread)
        assert icons.poll() == CHOICES[:1]
    assert icons.sent_icons[-1] == ("club", None)
    assert icons.sent[-1] == ("club", 2)
    assert len(caplog.records) == 1
    assert "Robot" not in caplog.text
    icons.save(ROBOTS)
    assert icons.icons() == [("club", b"robot")]


def test_no_icons_in_the_file(icons, caplog):
    icons.provider.on_settings([CLUB])
    without = {key: value for key, value in ROBOTS.items() if key != "icon"}
    icons.save(without, BAKERY)  # only one of them: it may be new
    assert icons.icons() == [("club", None)]
    assert caplog.records == []
    icons.save(without)
    icons.poll()
    assert "no icons on the Slack buttons" in caplog.text


@pytest.mark.parametrize("missing", ["order", "unreads"])
def test_icons_do_not_need_the_rest(icons, missing):
    """Neither the menu nor the numbers."""
    icons.provider.on_settings([CLUB])
    robots = {key: value for key, value in ROBOTS.items() if key != missing}
    teams = {} if missing == "unreads" else {"T2": {"unreads": {"unreadHighlights": 1}}}
    icons.write({"workspaces": {"T2": robots}, "webapp": {"teams": teams}})
    assert icons.icons() == [("club", None), ("club", b"robot")]
