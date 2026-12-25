"""For providers whose widgets can each show something else."""

from sidebox_host.link import Link
from sidebox_host.providers.base import Provider


class PerWidget(Provider):
    """Sends each widget its own messages, made with its settings, but only the ones that aren't
    what it got last.

    A subclass has send_to(), and calls send_changes() in its tick().
    """

    def __init__(self) -> None:
        self.settings: dict[str, dict] = {}  # of every widget, by its name
        # What every widget got last, by its name and the topic: the image, if any, and the fields
        self.sent: dict[tuple[str, str], tuple[bytes | None, dict]] = {}

    def on_settings(self, widgets: list[dict]) -> None:
        self.settings = {widget["name"]: widget.get("settings", {}) for widget in widgets}
        # The next widget may get the name of one that left
        self.sent = {key: sent for key, sent in self.sent.items() if key[0] in self.settings}

    def on_connect(self, board: Link) -> None:
        self.sent = {}
        self.send_changes(board)

    def send_changes(self, board: Link) -> None:
        for name, settings in self.settings.items():
            self.send_to(board, name, settings)

    def send_to(self, board: Link, name: str, settings: dict) -> None:
        """Send this widget everything that it shows, with send_if_new()."""
        raise NotImplementedError

    def send_if_new(
        self, board: Link, name: str, topic: str, image: bytes | None = None, /, **fields
    ) -> None:
        """Send this widget a topic, unless it's what it got last. `image`: the pixels, for a BLOB.

        Don't change a list or dict in `fields` afterwards, but pass a new one: what's compared is
        the same object, so the change would never be sent."""
        if self.sent.get((name, topic)) == (image, fields):
            return
        self.sent[name, topic] = (image, fields)
        if image is None:
            board.send(topic, widget=name, **fields)
        else:
            board.send_blob(topic, image, widget=name, **fields)
