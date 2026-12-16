"""Slack: opens it on the Mac, in the workspace of the button that was tapped, how many mentions and
direct messages are unread there, and the workspace's icon.

Topics: slack.unread and slack.icon, which each `slack` widget gets for its own workspace.
Action: slack.open.

The workspace is in the settings of a `slack` widget: its id, e.g. "T0123ABCD". Without one, Slack
just comes to the front, all workspaces count, and there's no icon. "image" is the name of one of
the user's own images in IMAGES, which takes the icon's place.

The ones to choose from, the numbers and the links to the icons come from a file that the Slack app
keeps for itself (STATE), so there's no login. It isn't documented, so after an update of Slack
there may be none until this is fixed.
"""

import json
import logging
import re
import subprocess
from pathlib import Path

from AppKit import NSRunningApplication

from sidebox_host import artwork
from sidebox_host.artwork import ICON_SIDE
from sidebox_host.choices import Choices
from sidebox_host.layout_file import LAYOUT
from sidebox_host.link import Link
from sidebox_host.providers.base import Provider
from sidebox_host.slack_icons import SlackIcons

BUNDLE_ID = "com.tinyspeck.slackmacgap"
APP = ["-b", BUNDLE_ID]  # for `open`
WORKSPACE_ID = re.compile("T[0-9A-Z]+")
STATE = Path.home() / "Library/Application Support/Slack/storage/root-state.json"
IMAGES = LAYOUT.with_name("images")  # the Mac app puts them there (configurator/mac/Images.swift)
POLL_S = 1.0  # looking at the file's date takes next to nothing. Reading it takes ~1ms

log = logging.getLogger(__name__)


class StateError(Exception):
    """Slack's file isn't what we expect."""


def is_workspace_id(value: object) -> bool:
    """Whether a tap can open it. It ends up in a link, so nothing else may get in there."""
    return isinstance(value, str) and WORKSPACE_ID.fullmatch(value) is not None


def is_running() -> bool:
    return len(NSRunningApplication.runningApplicationsWithBundleIdentifier_(BUNDLE_ID)) > 0


def unexpected(error: Exception) -> StateError:
    # Not its repr(): that can have the whole file in it
    return StateError(f"Slack's file isn't what we expect ({type(error).__name__}: {error})")


def parse_state(content: bytes) -> dict:
    try:
        return json.loads(content)
    except (ValueError, RecursionError) as e:
        raise unexpected(e) from e


def parse_workspaces(state: dict) -> list[dict]:
    """The workspaces in Slack's file that a button can open, in Slack's order, as `choices`."""
    try:
        found = sorted(state["workspaces"].values(), key=lambda each: each["order"])
        workspaces = [
            {"value": each["id"], "label": each["name"]}
            for each in found
            if is_workspace_id(each["id"])
        ]
    except (KeyError, TypeError, AttributeError) as e:
        raise unexpected(e) from e
    if found and not workspaces:
        raise StateError("no workspace in Slack's file has an id like T0123ABCD")
    return workspaces


def parse_unread(state: dict) -> dict[str, int]:
    """How many mentions and direct messages are unread in each workspace in Slack's file, by its
    id. It's what Slack counts for its Dock icon."""
    try:
        signed_in = {each["id"] for each in state["workspaces"].values()}
        unread = {
            id: team["unreads"]["unreadHighlights"]
            for id, team in state["webapp"]["teams"].items()
            # It also has ones that you've left, and a new one may not have its number yet
            if id in signed_in and "unreads" in team
        }
    except (KeyError, TypeError, AttributeError) as e:
        raise unexpected(e) from e
    if not all(type(count) is int and count >= 0 for count in unread.values()):
        raise StateError("an unread count in Slack's file isn't a number")
    if signed_in and not unread:  # none at all would look like good news
        raise StateError("Slack's file has no unread counts")
    return unread


def parse_icon_links(state: dict) -> dict[str, str]:
    """The link to each workspace's icon in Slack's file, by the workspace's id."""
    try:
        signed_in = state["workspaces"].values()
        links = {each["id"]: each["icon"]["image_68"] for each in signed_in if "icon" in each}
    except (KeyError, TypeError, AttributeError) as e:
        raise unexpected(e) from e
    if not all(isinstance(link, str) for link in links.values()):
        raise StateError("a link to an icon in Slack's file isn't text")
    if signed_in and not links:
        raise StateError("Slack's file has no icons")
    return links


def what_to_open(settings: dict) -> list[str]:
    """The arguments for `open`, for a button with these settings."""
    workspace = settings.get("workspace")
    if workspace is None:
        return APP
    if not is_workspace_id(workspace):
        log.warning("not the id of a Slack workspace: %r. It looks like T0123ABCD", workspace)
        return APP
    return [f"slack://open?team={workspace}"]


class Slack(Provider):
    name = "slack"
    widgets = ("slack",)

    def __init__(self, file: Path = STATE, images: Path = IMAGES) -> None:
        self.settings: dict[str, dict] = {}  # of every button, by its name
        self.file = file
        self.version: tuple[int, int] | None = None  # of the file, when it was last read
        self.workspaces: list[dict] = []
        self.unread: dict[str, int] | None = None  # by workspace. None: we don't know
        self.running = False  # whether Slack is
        self.icon_links: dict[str, str] = {}  # by workspace
        self.icons = SlackIcons()
        self.image_folder = images
        self.images: dict[str, bytes | None] = {}  # by name. None: it can't be shown
        self.sent: dict[str, int | None] = {}  # the last count each button got, by its name
        self.sent_icons: dict[str, bytes | None] = {}  # the same for its icon
        self.next_poll = 0.0
        self.problems: list[str] = []  # with the file, as of its last version

    @property
    def choices(self) -> Choices:
        return {"slack": {"workspace": [self.with_icon(each) for each in self.workspaces]}}

    def with_icon(self, workspace: dict) -> dict:
        icon = self.icons.get(self.icon_links.get(workspace["value"]))
        return workspace | {"icon": icon.url} if icon else workspace

    def on_settings(self, widgets: list[dict]) -> None:
        self.settings = {widget["name"]: widget.get("settings", {}) for widget in widgets}
        # The next button may get the name of one that left
        self.sent = {name: sent for name, sent in self.sent.items() if name in self.settings}
        self.sent_icons = {
            name: sent for name, sent in self.sent_icons.items() if name in self.settings
        }

    def on_connect(self, board: Link) -> None:
        self.sent = {}
        self.sent_icons = {}
        self.send_changes(board)

    def tick(self, board: Link, now: float) -> None:
        if now >= self.next_poll:
            self.next_poll = now + POLL_S
            self.running = is_running()
            self.poll_file()
        if self.settings:
            # All of them, so that the Mac app has the icon of whichever workspace is chosen. The
            # ones that the board needs go first.
            needed = {self.icon_link(settings) for settings in self.settings.values()}
            links = sorted(self.icon_links.values(), key=lambda link: link not in needed)
            self.icons.update(links, now)
        self.send_changes(board)

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        if action != "slack.open":
            log.warning("ignoring bad action %s", msg)
            return
        log.info("%s", msg)
        settings = self.settings.get(msg.get("widget"), {})  # it may have just left the layout
        subprocess.Popen(["/usr/bin/open", *what_to_open(settings)])  # without waiting for Slack

    def poll_file(self) -> None:
        """Read Slack's file, if it's another one than the last time."""
        try:
            info = self.file.stat()
            version = (info.st_ino, info.st_mtime_ns)
            if version == self.version:
                return
            content = self.file.read_bytes()
        except OSError as e:
            self.version, self.workspaces, self.unread = None, [], None
            self.icon_links = {}
            self.report([f"can't read Slack's file: {e}"])
            return
        self.version = version
        self.read(content)

    def read(self, content: bytes) -> None:
        """Take what we can from Slack's file. The workspaces, the numbers and the icons are in
        different places there, so one of them can be missing without the others."""
        self.workspaces, self.unread, self.icon_links = [], None, {}
        try:
            state = parse_state(content)
        except StateError as e:
            self.report([str(e)])
            return
        problems = []
        try:
            self.workspaces = parse_workspaces(state)
        except StateError as e:
            problems.append(f"no workspaces to choose from in the Mac app: {e}")
        try:
            self.unread = parse_unread(state)
        except StateError as e:
            problems.append(f"no badges on the Slack buttons: {e}")
        try:
            self.icon_links = parse_icon_links(state)
        except StateError as e:
            problems.append(f"no icons on the Slack buttons: {e}")
        self.report(problems)

    def report(self, problems: list[str]) -> None:
        for problem in problems:
            if problem not in self.problems:  # say it once, not for every new version
                log.warning("%s", problem)
        self.problems = problems

    def count(self, settings: dict) -> int | None:
        """How many are unread, for a button with these settings. None: we don't know."""
        if self.unread is None or not self.running:  # the file keeps its numbers after Slack quits
            return None
        workspace = settings.get("workspace")
        if workspace is None:
            return sum(self.unread.values())
        return self.unread.get(workspace) if isinstance(workspace, str) else None

    def icon_link(self, settings: dict) -> str | None:
        """Where the icon for a button with these settings is, if it has one."""
        workspace = settings.get("workspace")
        return self.icon_links.get(workspace) if isinstance(workspace, str) else None

    def icon(self, settings: dict) -> bytes | None:
        """The pixels for a button with these settings. None: it has no icon, or not yet."""
        own = self.own_image(settings)
        icon = self.icons.get(self.icon_link(settings))
        return own or (icon.pixels if icon else None)

    def own_image(self, settings: dict) -> bytes | None:
        """The user's own image for a button with these settings, if it has one."""
        name = settings.get("image")
        if not isinstance(name, str):
            return None
        if name not in self.images:  # once is enough: the app never changes an image
            self.images[name] = read_image(self.image_folder / name)
        return self.images[name]

    def send_changes(self, board: Link) -> None:
        """Send every button its number and its icon, if they aren't what it got last. Another
        workspace in its settings can change them too."""
        for name, settings in self.settings.items():
            count = self.count(settings)
            if name not in self.sent or count != self.sent[name]:
                self.sent[name] = count
                board.send("slack.unread", widget=name, count=count)
            icon = self.icon(settings)
            if name not in self.sent_icons or icon != self.sent_icons[name]:
                self.sent_icons[name] = icon
                send_icon(board, name, icon)


def read_image(file: Path) -> bytes | None:
    try:
        return artwork.icon(file.read_bytes())
    except Exception as e:  # noqa: BLE001 - there's no list of what a broken image can raise
        log.warning("can't show your own image on a Slack button: %s", e)
        return None


def send_icon(board: Link, widget: str, icon: bytes | None) -> None:
    if icon is None:  # without an image, it says that there's none
        board.send("slack.icon", widget=widget)
    else:
        side = {"w": ICON_SIDE, "h": ICON_SIDE}
        board.send_blob("slack.icon", icon, widget=widget, **side, format="rgb565a8")
