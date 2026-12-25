#!/usr/bin/env -S uv run --quiet --project host --group browser
"""Take a screenshot of the editor's page, as big as a new window of the Mac app.

Run it from the top of the repo:

    configurator/tests/screenshot.py out.png
    configurator/tests/screenshot.py out.png --dark --select github
    configurator/tests/screenshot.py out.png --layout sim/layouts/copies.json --scene not_saved
    configurator/tests/screenshot.py out.png --layout sim/layouts/pages.json --page 2
    configurator/tests/screenshot.py out.png --scene spotify_expired
    configurator/tests/screenshot.py out.png --select player --scene spotify_account

It doesn't need the Mac app or the helper: the page talks to the fake Mac from the tests. What the
app puts over the page isn't in the picture: the window's buttons, the title and the toolbar. There
is empty room for them at the top.

The time is always the same, and one pixel of the sidebox's screen is one pixel in the PNG. Both are
like in the simulator's screenshots, so the two can be held against each other.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from fake_mac import DEFAULT_LAYOUT, SETUP, open_page
from playwright.sync_api import Page, Playwright, sync_playwright
from sidebox_host.layout_file import LayoutError, parse

WINDOW = {"width": 1258, "height": 878}  # as in configurator/mac/EditorWindow.swift
TIME = "2026-12-14T15:34:00"  # DEFAULT_TIME in sim/main.c

# The workspaces that have an icon in the simulator (widgets/slack/fake.c), and are in the layouts
# for the tests
CHOICES = {
    "slack": {
        "workspace": [
            {"value": "T0SAMPLE1", "label": "Robot Club"},
            {"value": "T0SAMPLE2", "label": "Night Bakery"},
        ]
    },
}

# The same icons as in the simulator. Only the page can draw them, since they are from design/
ICONS = """
const [club, bakery] = mac.state.choices.slack.workspace;
club.icon = workspaceIconUrl(WORKSPACE_ICONS.robots);
bakery.icon = workspaceIconUrl(WORKSPACE_ICONS.bakery);
sidebox.onchange();
"""

# For the Firmware row: as long as real ones, with what the page shows first
HASHES = """
const SAMPLE_HASH = '5272226bc56b'.padEnd(64, '0');
const OLDER_HASH = '80653975481c'.padEnd(64, '1');
"""

# A Spotify account, as the Mac has it
SPOTIFY = """
const SAMPLE_ACCOUNT = {
  name: 'Alex Rivera', clientId: '3f9a1c27d84b4e6f9b0c5d2e7a8f1b46', expired: false,
};
"""

# A new Mac and a new board. The rest is in the scene
SET_UP = f"""
const setUp = (state) => {{
  mac.state.connected = false;
  mac.state.setup = {{ ...{json.dumps(SETUP)}, ...state }};
  sidebox.onchange();
}};
const BOARD = '/dev/cu.usbmodem5C0000001';
"""

# What happens on the Mac once the page is open
SCENES = {
    "connected": "",
    "not_connected": "mac.state.connected = false; sidebox.onchange()",
    "not_saved": "mac.fail = `can't write the file (No space left on device)`; store.save()",
    "mistake": "mac.state.error = 'clock and claude overlap'; sidebox.onchange()",
    "preferences": "sidebox.oncommand('preferences')",
    "firmware_current": """
        mac.state.firmware = { available: false, board: SAMPLE_HASH, app: SAMPLE_HASH };
        sidebox.onchange();
        sidebox.oncommand('preferences');
    """,
    "firmware_available": """
        mac.state.firmware = { available: true, board: OLDER_HASH, app: SAMPLE_HASH };
        sidebox.onchange();
        sidebox.oncommand('preferences');
    """,
    "firmware_updating": "sidebox.updateFirmware(); sidebox.oncommand('preferences')",
    "dev_helper": """
        mac.state.helper = { kind: 'dev', checkout: '/Users/alex/Projects/sidebox' };
        sidebox.onchange();
        sidebox.oncommand('preferences');
    """,
    "helper_stopped": """
        mac.state.connected = false;
        mac.state.helper = { kind: 'stopped' };
        sidebox.onchange();
        sidebox.oncommand('preferences');
    """,
    "behind": "sidebox.look.active = false; sidebox.onlook()",
    "spotify_account": "mac.state.accounts = { spotify: SAMPLE_ACCOUNT }; sidebox.onchange()",
    "spotify_account_expired": """
        mac.state.accounts = { spotify: { ...SAMPLE_ACCOUNT, expired: true } };
        sidebox.onchange();
    """,
    "spotify_connected": """
        mac.state.accounts = { spotify: SAMPLE_ACCOUNT };
        sidebox.onchange();
        sidebox.oncommand('preferences');
    """,
    "spotify_expired": """
        mac.state.accounts = { spotify: { ...SAMPLE_ACCOUNT, expired: true } };
        sidebox.onchange();
        sidebox.oncommand('preferences');
    """,
    "spotify_sheet": "sidebox.oncommand('preferences'); accountButton.click()",
    "spotify_error": """
        mac.fail = 'Sign-in canceled. If Spotify showed an error, check your app\u2019s '
          + 'Client ID and Redirect URI, then try again.';
        sidebox.oncommand('preferences');
        accountButton.click();
        clientIdField.value = SAMPLE_ACCOUNT.clientId;
        connectButton.click();
    """,
    "spotify_reconnect": """
        mac.state.accounts = { spotify: { ...SAMPLE_ACCOUNT, expired: true } };
        sidebox.onchange();
        sidebox.oncommand('preferences');
        store.read().then(() => accountButton.click());
    """,
    "setup": "setUp({})",
    "setup_found": "setUp({ boards: [BOARD] })",
    "setup_installing": "setUp({ boards: [BOARD], installing: { percent: 42 } })",
    "setup_no_answer": """
        setUp({ boards: [BOARD], failure: { port: BOARD, reason: 'no_answer' } });
    """,
    "setup_move": "setUp({ boards: [BOARD], installed: true })",
    "setup_reinstall": """
        setUp({ first: false, boards: [BOARD] });
        mac.state.connected = true;
        mac.state.firmware = { available: false, board: SAMPLE_HASH, app: SAMPLE_HASH };
        store.read().then(() => {
          sidebox.oncommand('preferences');
          store.afterReading(() => updateFirmware.click());
        });
    """,
    "setup_done": """
        mac.state.firmware = { available: false, board: SAMPLE_HASH, app: SAMPLE_HASH };
        setUp({ sidebox: true });
        mac.state.connected = true;
    """,
}


def read(file: Path) -> dict:
    """A layout file, as the page gets it from the Mac app: also if there's a mistake in it."""
    try:
        return {"layout": parse(file.read_bytes())}
    except LayoutError as e:
        return {"layout": None, "error": str(e)}


def show(page: Page, state: dict, scene: str, number: int, select: str | None) -> None:
    page.set_default_timeout(5000)
    page.clock.set_fixed_time(TIME)
    open_page(page, **state, choices=CHOICES)
    if number > 1:
        page.get_by_role("button", name=f"Page {number} of").click()
    if select:
        page.locator(f""".place[data-key$=',"{select}"]']""").click()
    page.evaluate(f"{{ {ICONS} {HASHES} {SPOTIFY} {SET_UP} {SCENES[scene]} }}")
    page.wait_for_timeout(100)  # until the page has heard about it
    page.wait_for_function("!store.updating")


def launch(playwright: Playwright):
    """WebKit, since the app uses that too. Downloads it the first time, like tools/check.sh."""
    if not Path(playwright.webkit.executable_path).exists():
        # GC would delete the browsers of other projects
        env = os.environ | {"PLAYWRIGHT_SKIP_BROWSER_GC": "1"}
        install = [sys.executable, "-m", "playwright", "install", "webkit"]
        subprocess.run(install, env=env, check=True)
    return playwright.webkit.launch()


def main() -> None:
    parser = argparse.ArgumentParser(description="Take a screenshot of the editor.")
    parser.add_argument("png", type=Path, help="where to put it")
    parser.add_argument("--dark", action="store_true", help="in dark mode")
    parser.add_argument(
        "--layout",
        type=Path,
        metavar="FILE",
        help="a layout file instead of the default layout. If it has a mistake, the page says so",
    )
    parser.add_argument(
        "--page", type=int, default=1, metavar="NUMBER", help="which page to show, counted from 1"
    )
    parser.add_argument(
        "--select",
        metavar="NAME",
        help="click a widget, to see its settings. NAME is its name in the layout: github, "
        "macro-mic, slack-2, ...",
    )
    parser.add_argument(
        "--scene",
        choices=SCENES,
        default="connected",
        help="not_saved: saving failed. behind: another window is in front. mistake: the file had "
        "none when it was opened, but now it has. preferences: the sidebox's own settings are "
        "open. spotify_account*: a Spotify account, for the settings that need one. spotify_*: the "
        "account in the same dialog, or the sheet that connects it. setup*: a new board",
    )
    args = parser.parse_args()

    state = read(args.layout) if args.layout else {"layout": DEFAULT_LAYOUT}
    with sync_playwright() as playwright:
        browser = launch(playwright)
        page = browser.new_page(viewport=WINDOW, color_scheme="dark" if args.dark else "light")
        show(page, state, args.scene, args.page, args.select)
        page.screenshot(path=args.png, animations="disabled")  # the clock's digits have rolled in
        browser.close()


if __name__ == "__main__":
    main()
