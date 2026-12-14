"""Main loop: keeps the board connected and drives the providers.

Run with `uv run --project host sidebox-host [--port /dev/cu.usbmodemXXXX]`.
"""

import argparse
import time

from Foundation import NSDate, NSDefaultRunLoopMode, NSRunLoop

from sidebox_host.link import Link, LinkError
from sidebox_host.providers import ALL, Provider

LOOP_S = 0.02  # how often providers tick and board actions are read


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
    print(f"  no provider for action: {action}")


def run(port: str | None) -> None:
    providers = [cls() for cls in ALL]
    board = Link(port)
    next_connect = 0.0
    print("Looking for sidebox... (Ctrl+C to quit)")

    while True:
        pump_run_loop(LOOP_S)
        now = time.monotonic()
        try:
            if not board.connected and now >= next_connect:
                next_connect = now + 1.0
                if board.connect():
                    for p in providers:
                        p.on_connect(board)
            for msg in board.receive():
                dispatch(providers, board, msg)
            for p in providers:
                p.tick(board, now)
        except LinkError as e:
            print(f"Lost connection to sidebox ({e}), retrying...")
            board.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="sidebox Mac helper")
    parser.add_argument("--port", help="the board's serial port (default: find it by USB name)")
    args = parser.parse_args()
    try:
        run(args.port)
    except KeyboardInterrupt:
        pass
    except PermissionError as e:
        raise SystemExit(str(e)) from None
