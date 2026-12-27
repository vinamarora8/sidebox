"""The editor page with a fake Mac, for the page tests and for screenshots.

Nothing here touches the real layout file.
"""

import json
from pathlib import Path

from playwright.sync_api import Page
from sidebox_host.layout_file import DEFAULT

PAGE = (Path(__file__).parents[1] / "index.html").as_uri()
DEFAULT_LAYOUT = json.loads(DEFAULT.read_text())

# What the Mac app provides (see README.md), with a layout file that's only a variable.
# `saves` is every layout that got saved, and `images` has the saved images by name. `fail` makes
# saving and connecting fail, with that message, and `hold` keeps them waiting. `shown` is what the
# app would show right now: the status, and the commands that can be clicked. `opened` has the web
# pages that the page opened, and `copied` what it copied. `installs` are the ports of the boards
# that it installed firmware on, which starts but never gets anywhere by itself. Spotify's login
# always says yes, as Alex, and never opens.
FAKE_MAC = """
window.mac = {
  saves: [], shown: null, fail: null, hold: null, images: {}, opened: [], copied: null,
  installs: [], state: %s,
};
navigator.clipboard.writeText = async (text) => { mac.copied = text; };
window.sidebox = {
  look: %s,
  get: async () => structuredClone(mac.state),
  startHelper: async () => {
    mac.state.helper = { kind: 'sidebox' };
    sidebox.onchange();
  },
  updateFirmware: async () => {
    mac.state.connected = false;
    mac.state.helper = { kind: 'stopped' };
    mac.state.firmware = { progress: 'Sending firmware (42%%)' };
    sidebox.onchange();
  },
  installFirmware: async (port) => {
    mac.installs.push(port);
    delete mac.state.setup.failure;
    mac.state.setup.installing = { percent: null };
    sidebox.onchange();
  },
  openLoginItems: async () => { mac.opened.push('Login Items'); },
  save: async (layout) => {
    const copy = structuredClone(layout);
    if (mac.hold) await mac.hold;
    if (mac.fail) throw new Error(mac.fail);
    mac.state.layout = copy;
    delete mac.state.error;
    mac.saves.push(copy);
  },
  saveImage: async (png) => {
    if (mac.hold) await mac.hold;
    if (mac.fail) throw new Error(mac.fail);
    const name = `${Object.keys(mac.images).length + 1}.png`;
    mac.images[name] = png;
    return name;
  },
  image: async (name) => mac.images[name] ?? null,
  connectSpotify: async (clientId) => {
    if (mac.hold) await mac.hold;
    if (mac.fail) throw new Error(mac.fail);
    mac.state.accounts = { spotify: { name: 'Alex', clientId, expired: false } };
  },
  disconnectSpotify: async () => { mac.state.accounts = {}; },
  open: (url) => { mac.opened.push(url); },
  show: (state) => { mac.shown = structuredClone(state); },
};
"""

# What configurator/mac/Look.swift gives for the app's window, with macOS's default settings
LOOK = {
    "titleBar": 52,
    "left": 240,
    "right": 232,
    "active": True,
    "colors": {
        "window": "light-dark(rgb(255 255 255 / 1.0), rgb(30 30 30 / 1.0))",
        "separator": "light-dark(rgb(0 0 0 / 0.1), rgb(255 255 255 / 0.1))",
        "accent": "light-dark(rgb(0 122 255 / 1.0), rgb(0 122 255 / 1.0))",
        "sidebar": "light-dark(rgb(248 248 248 / 1.0), rgb(48 48 48 / 1.0))",
        "sidebarInactive": "light-dark(rgb(243 243 243 / 1.0), rgb(41 41 41 / 1.0))",
    },
}

# The setup of a new board: nothing is plugged in yet
SETUP = {
    "first": True,
    "installed": False,
    "boards": [],
    "sidebox": False,
    "helperOff": False,
}


def open_page(page: Page, layout: dict | None, **state) -> None:
    """Open the editor with a layout. `state` is for the other things that its get() returns."""
    fine = {
        "defaultLayout": DEFAULT_LAYOUT,
        "connected": True,
        "choices": {},
        "helper": {"kind": "sidebox"},
        "firmware": None,
        "accounts": {},
        "setup": None,
    }
    page.add_init_script(
        FAKE_MAC % (json.dumps(fine | {"layout": layout} | state), json.dumps(LOOK))
    )
    page.goto(PAGE)
    page.emulate_media(reduced_motion="reduce")  # so that everything is where it ends up
    # It has its size, and has heard back from the Mac. Takes a while on a busy Mac
    page.wait_for_function("board.style.transform && store.defaultLayout")
