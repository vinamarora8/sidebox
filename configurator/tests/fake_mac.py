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
# saving fail, `hold` keeps saves waiting. `shown` is what the app would show right now: the status,
# and the commands that can be clicked.
FAKE_MAC = """
window.mac = { saves: [], shown: null, fail: null, hold: null, images: {}, state: %s };
window.sidebox = {
  get: async () => structuredClone(mac.state),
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
  show: (state) => { mac.shown = structuredClone(state); },
};
"""


def open_page(page: Page, layout: dict | None, **state) -> None:
    """Open the editor with a layout. `state` is for the other things that its get() returns."""
    fine = {"defaultLayout": DEFAULT_LAYOUT, "connected": True, "choices": {}}
    page.add_init_script(FAKE_MAC % json.dumps(fine | {"layout": layout} | state))
    page.goto(PAGE)
    page.emulate_media(reduced_motion="reduce")  # so that everything is where it ends up
    # It has its size, and has heard back from the Mac. Takes a while on a busy Mac
    page.wait_for_function("board.style.transform && store.defaultLayout")
