from PIL import Image

from sidebox_host.choices import Choices
from sidebox_host.link import Link


class Provider:
    """One feature on the Mac side: publishes its topics to the board and handles its actions.

    Topics and actions are namespaced by `name`: the spotify provider sends "spotify.state"
    and handles "spotify.next". The README.md next to a provider documents them.

    All methods run on the helper's main loop, so keep them quick (no long blocking calls).
    """

    name: str = ""
    widgets: tuple[str, ...] = ()  # the widgets it's for, by `type` in the layout

    @property
    def choices(self) -> Choices:
        """What settings of your `widgets` can be set to, where only the Mac knows. The Mac app
        offers these (see choices.py). They can change at any time."""
        return {}

    @property
    def artwork(self) -> Image.Image | None:
        """Art for the backdrop, behind all widgets, e.g. the cover of what's playing. None if
        there is none right now. The helper shows it blurred while one of your `widgets` is on the
        screen, and a color otherwise (see backdrop.py).

        Keep the same object while it's the same art: a new one is blurred and sent to the board
        again (~1MB). It's read all the time, so don't compute it here."""
        return None

    def on_settings(self, widgets: list[dict]) -> None:
        """Your widgets in the layout, each with its `name`, and its `settings` if it has any.
        Called at startup and whenever the layout changes. Apply them here on the Mac: the board
        doesn't get them, only what you send.

        If they can make a difference between two widgets of a kind, send each its own topic, with
        its name as `widget`: PerWidget (per_widget.py) does that. Keep what you know about one by
        that name, and only as long as it's in here: after it left, a new widget can get the same
        name."""

    def on_connect(self, board: Link) -> None:
        """Send your full current state, also what didn't change since the last time.

        Called when the board (re)connected, and when one of your `widgets` was added to the layout:
        right after the board got that layout, and after `on_settings()`. Not when one only moved.
        """

    def tick(self, board: Link, now: float) -> None:
        """Called every ~20ms (`now` is time.monotonic()). Send what changed, on your own
        schedule."""

    def on_action(self, board: Link, action: str, msg: dict) -> None:
        """The board sent an action in your namespace, e.g. "spotify.next". `msg["widget"]` is the
        name of the widget it comes from."""
