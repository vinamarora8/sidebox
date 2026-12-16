from collections.abc import Mapping
from types import MappingProxyType

from sidebox_host.link import Link


class Provider:
    """One feature on the Mac side: publishes its topics to the board and handles its actions.

    Topics and actions are namespaced by `name`: the spotify provider sends "spotify.state"
    and handles "spotify.next". Every topic and action is documented in docs/protocol.md.

    All methods run on the helper's main loop, so keep them quick (no long blocking calls).
    """

    name: str = ""
    widgets: tuple[str, ...] = ()  # the widgets whose settings it wants, by `type` in the layout
    # What a setting of those can be set to, if only the Mac knows. The app offers them: see
    # choices.py. It can change at any time, so this may also be a property.
    choices: Mapping[str, list[dict]] = MappingProxyType({})

    def on_settings(self, widgets: list[dict]) -> None:
        """Your widgets in the layout, each with its `settings` if it has any. Called at startup
        and whenever the layout changes. Apply them here on the Mac: the board doesn't get them,
        only what you send."""

    def on_connect(self, board: Link) -> None:
        """The board (re)connected: send your full current state."""

    def tick(self, board: Link, now: float) -> None:
        """Called every ~20ms (`now` is time.monotonic()). Send what changed, on your own
        schedule."""

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        """The board sent an action in your namespace, e.g. "spotify.next"."""
