import time
from datetime import datetime

from sidebox_host.link import Link
from sidebox_host.providers.base import Provider


class Clock(Provider):
    """Wall-clock time, sent every second (topic `clock`).

    It doubles as the heartbeat: the board shows "Waiting for the Mac" when it stops.
    """

    name = "clock"
    widgets = ("clock",)

    def __init__(self) -> None:
        self.next_send = 0.0

    def on_connect(self, board: Link) -> None:
        self.send(board)

    def tick(self, board: Link, now: float) -> None:
        if now >= self.next_send:
            self.send(board)

    def send(self, board: Link) -> None:
        self.next_send = time.monotonic() + 1.0
        offset = datetime.now().astimezone().utcoffset()
        board.send(
            "clock",
            unix=int(time.time()),
            utc_offset=int(offset.total_seconds()) if offset else 0,
        )
