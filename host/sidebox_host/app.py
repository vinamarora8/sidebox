"""Main loop: keeps the board connected, sends it the layout and the backdrop, and drives the
providers.

Run with `uv run --project host sidebox-host [--port /dev/cu.usbmodemXXXX]`.
"""

import argparse
import contextlib
import logging
import time

from Foundation import NSDate, NSDefaultRunLoopMode, NSRunLoop

from sidebox_host.backdrop import Backdrop
from sidebox_host.choices import Choices, ChoicesFile
from sidebox_host.connected import ConnectedLock
from sidebox_host.layout import Layout
from sidebox_host.link import Link, LinkError
from sidebox_host.providers import Provider, find

LOOP_S = 0.02  # how often providers tick and board actions are read

# Don't rely on the order: a provider has to work before and after any other
ALL = find()

log = logging.getLogger(__name__)


def pump_run_loop(seconds: float) -> None:
    """Let Cocoa deliver macOS notifications (e.g. Spotify's) for up to `seconds`."""
    end = time.monotonic() + seconds
    NSRunLoop.currentRunLoop().runMode_beforeDate_(
        NSDefaultRunLoopMode, NSDate.dateWithTimeIntervalSinceNow_(seconds)
    )
    # runMode returns immediately when there's nothing to wait on, so don't busy-loop
    remaining = end - time.monotonic()
    if remaining > 0:
        time.sleep(remaining)


def dispatch(providers: list[Provider], board: Link, msg: dict) -> None:
    """Route an action like "spotify.next" to the provider named "spotify"."""
    action = msg.get("action")
    if not isinstance(action, str):
        return
    name = action.split(".", 1)[0]
    for p in providers:
        if p.name == name:
            p.on_action(board, action, msg)
            return
    log.warning("no provider for action %s", action)


def give_settings(layout: Layout, providers: list[Provider]) -> None:
    for p in providers:
        p.on_settings(layout.widgets(p.widgets))


def resend_for_added(layout: Layout, providers: list[Provider], board: Link) -> None:
    """A widget that's new on the screen needs something to show, and some topics are otherwise only
    sent when they change."""
    for p in providers:
        if layout.has_added(p.widgets):
            p.on_connect(board)


def all_choices(providers: list[Provider]) -> Choices:
    return {widget: choices for p in providers for widget, choices in p.choices.items()}


def run(port: str | None) -> None:
    providers = [cls() for cls in ALL]
    layout = Layout()
    layout.reload()
    give_settings(layout, providers)
    backdrop = Backdrop()
    board = Link(port)
    connected = ConnectedLock()
    choices = ChoicesFile()
    next_connect = 0.0
    log.info("looking for sidebox...")

    while True:
        pump_run_loop(LOOP_S)
        now = time.monotonic()
        try:
            if layout.poll(now):
                give_settings(layout, providers)
                layout.send(board)
                resend_for_added(layout, providers, board)
            if not board.connected and now >= next_connect:
                next_connect = now + 1.0
                if board.connect():
                    layout.send(board)  # first: the board shows nothing until it has one
                    connected.update(True)
                    board.send("firmware.status")
                    backdrop.on_connect()
                    for p in providers:
                        p.on_connect(board)
            for msg in board.receive():
                if msg.get("action") == "firmware.status":
                    connected.firmware(msg.get("hash"))
                else:
                    dispatch(providers, board, msg)
            for p in providers:
                p.tick(board, now)
            backdrop.update(board, layout, providers)  # after them: their art may have changed
        except LinkError as e:
            log.info("lost connection to sidebox (%s), retrying", e)
            board.close()
            connected.update(False)
        choices.update(all_choices(providers))


def main() -> None:
    parser = argparse.ArgumentParser(description="sidebox Mac helper")
    parser.add_argument("--port", help="the board's serial port (default: find it by USB name)")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    with contextlib.suppress(KeyboardInterrupt):
        run(args.port)
