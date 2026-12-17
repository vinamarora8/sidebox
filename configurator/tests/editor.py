"""What the tests of the editor's page share: the page itself, and layouts to open it with."""

import base64

from fake_mac import DEFAULT_LAYOUT, LOOK, open_page
from playwright.sync_api import Page

SMALLEST = {"width": 860, "height": 466}  # as in configurator/mac/EditorWindow.swift
SETTLE_MS = 300  # more than the page waits before the other widgets move


class Editor:
    """The page with a layout, and what one can do with it. Positions are in board pixels."""

    def __init__(self, page: Page, layout: dict, **state) -> None:
        self.page = page
        self.errors: list[str] = []
        page.set_default_timeout(2000)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        open_page(page, layout, **state)

    def settle(self) -> None:
        """Wait until the page has heard back from the Mac."""
        self.page.evaluate("new Promise((done) => setTimeout(done, 50))")

    # What the page shows

    def place(self, name: str):
        return self.page.locator(f'.place[aria-label^="{name}:"]')

    def shown(self) -> dict[str, tuple]:
        """Where each widget is: {name: (x, y)}."""
        return self.page.evaluate("""() => Object.fromEntries(
          [...document.querySelectorAll('.place')].map((place) => {
            const { e, f } = new DOMMatrix(getComputedStyle(place).transform);
            return [place.ariaLabel.split(':')[0], [Math.round(e), Math.round(f)]];
          }))""")

    def row(self, name: str):
        """A widget in the library."""
        return self.page.locator(f'.row[aria-label^="{name}:"]')

    def rows(self, selector: str = ".row") -> list[str]:
        """The names of the widgets in the library, from top to bottom."""
        return self.page.locator(f"{selector}:visible .name").all_text_contents()

    @property
    def on_screen(self) -> set[str]:
        """The ones that the library says are on the screen."""
        return set(self.rows(".row.on"))

    @property
    def message(self):
        return self.page.locator("#message")

    @property
    def settings(self):
        return self.page.locator("#settings")

    def switch(self, label: str):
        return self.settings.get_by_role("switch", name=label, exact=True)

    def button(self, label: str):
        return self.settings.get_by_role("button", name=label, exact=True)

    @property
    def menu(self):
        """The one for the workspace of a Slack button."""
        return self.settings.get_by_role("combobox", name="Workspace to open")

    def offered(self) -> list[str]:
        return self.menu.locator("option").all_text_contents()

    # What the app shows around it

    def expect_status(self, status: str) -> None:
        self.page.wait_for_function("(status) => mac.shown.status === status", arg=status)

    @property
    def commands(self) -> list[str]:
        """The ones that can be clicked."""
        self.settle()
        return self.page.evaluate("mac.shown.commands")

    # How the app's window looks

    def look(self, **changes) -> None:
        """Tell the page that something about it is different now."""
        self.page.evaluate("(look) => { sidebox.look = look; sidebox.onlook(); }", LOOK | changes)

    def style(self, selector: str, name: str) -> str:
        return self.page.locator(selector).evaluate(
            "(element, name) => getComputedStyle(element)[name]", name
        )

    # What was saved

    @property
    def saves(self) -> list[dict]:
        self.settle()
        return self.page.evaluate("mac.saves")

    @property
    def file(self) -> dict:
        self.settle()
        return self.page.evaluate("mac.state.layout")

    # What the user does

    def point(self, x: float, y: float) -> tuple[float, float]:
        box = self.page.locator("#board").bounding_box()
        scale = box["width"] / 720
        return box["x"] + x * scale, box["y"] + y * scale

    def press(self, name: str) -> tuple[float, float]:
        """Press a widget, 30px from its corner. Returns where that is."""
        x, y = self.shown()[name]
        self.page.mouse.move(*self.point(x + 30, y + 30))
        self.page.mouse.down()
        return x + 30, y + 30

    def click(self, name: str) -> None:
        self.press(name)
        self.page.mouse.up()

    def drag(self, name: str, x: float, y: float, steps: int = 5) -> None:
        """Drag a widget to (x, y), and hold it there."""
        self.press(name)
        self.page.mouse.move(*self.point(x + 30, y + 30), steps=steps)

    def drop(self, name: str, x: float, y: float, steps: int = 5) -> None:
        self.drag(name, x, y, steps)
        self.page.mouse.up()

    def drag_row(self, name: str, x: float, y: float) -> None:
        """Drag a widget out of the library, so that its middle is at (x, y)."""
        self.row(name).hover()
        self.page.mouse.down()
        self.page.mouse.move(*self.point(x, y), steps=5)

    def drag_to_library(self, name: str) -> None:
        self.press(name)
        self.page.mouse.move(100, 300, steps=5)

    def run(self, command: str) -> None:
        """Click one of the app's commands."""
        self.page.evaluate("(command) => sidebox.oncommand(command)", command)

    # What happens on the Mac

    def mac(self, script: str) -> None:
        """Change something there, and tell the page."""
        self.page.evaluate(f"{{ {script}; sidebox.onchange(); }}")
        self.settle()


def click_at(editor: Editor, widget: dict) -> None:
    editor.page.mouse.click(*editor.point(widget["x"] + 30, widget["y"] + 30))


# --- Layouts ------------------------------------------------------------------------------------


def moved(layout: dict, positions: dict[tuple, tuple]) -> dict:
    """The layout with some widgets somewhere else: {(type, id): (x, y)}."""
    widgets = [
        widget | dict(zip("xy", positions[key], strict=True)) if key in positions else widget
        for widget in layout["widgets"]
        for key in [(widget["type"], widget.get("id"))]
    ]
    return layout | {"widgets": widgets}


def without(layout: dict, *keys: tuple) -> dict:
    widgets = [w for w in layout["widgets"] if (w["type"], w.get("id")) not in keys]
    return layout | {"widgets": widgets}


MIC, GITHUB = ("macro", "mic"), ("github", None)
SWAPPED = moved(DEFAULT_LAYOUT, {MIC: (584, 584), GITHUB: (164, 584)})
MIC_NAME, GITHUB_NAME = "Mute mic", "GitHub"
SLACK_NAME = "Slack"
LOCK_NAME = "Lock"  # not in the default layout

BY_HAND = {
    "comment": "mine",
    "widgets": [
        {"type": "clock", "x": 5, "y": 7, "w": 252, "h": 182, "face": "round", "seconds": True},
        {"type": "made-up", "x": 300, "y": 11, "w": 300, "h": 100, "city": "<b>Delft</b>"},
        {"type": "macro", "id": "coffee", "x": 31, "y": 333, "w": 112, "h": 112, "cups": None},
        {"type": "constructor", "x": 600, "y": 600, "w": 50, "h": 50},
        {"type": "github", "x": 401, "y": 402, "w": 112, "h": 112, "settings": {"new": [1]}},
    ],
}


# --- GitHub buttons -----------------------------------------------------------------------------


def with_settings(**settings) -> dict:
    """The default layout, with settings for the GitHub button."""
    return DEFAULT_LAYOUT | {
        "widgets": [
            w | {"settings": settings} if w["type"] == "github" else w
            for w in DEFAULT_LAYOUT["widgets"]
        ]
    }


def badges(editor: Editor) -> list[str]:
    return editor.page.locator(".place .github .badge:visible").all_text_contents()


# The second one took the place of the mic button. Each shows another badge, to tell them apart.
FIRST = {"type": "github", "x": 584, "y": 584, "w": 112, "h": 112, "settings": {"show_read": False}}
SECOND = FIRST | {"name": "github-2", "x": 164, "settings": {"show_unread": False}}
NO_GITHUB = without(DEFAULT_LAYOUT, MIC, GITHUB)


def with_githubs(*githubs: dict) -> dict:
    return NO_GITHUB | {"widgets": [*NO_GITHUB["widgets"], *githubs]}


# --- Slack buttons ------------------------------------------------------------------------------


CLUB, BAKERY = {"value": "T2", "label": "Robot Club"}, {"value": "T1", "label": "Night  Bakery"}
ANY = "Whichever is open"


def choices(*workspaces: dict) -> dict:
    return {"slack": {"workspace": workspaces}}


def slack(**fields) -> dict:
    return {"type": "slack", "x": 584, "y": 584, "w": 112, "h": 112, **fields}


def only(*widgets: dict) -> dict:
    return {"widgets": list(widgets)}


def on_button(editor: Editor):
    return editor.page.locator(".place .slack .workspace-icon")


def picture(editor: Editor, width: int, height: int) -> bytes:
    """A PNG of one color."""
    url = editor.page.evaluate(f"""() => {{
      const canvas = document.createElement('canvas');
      Object.assign(canvas, {{ width: {width}, height: {height} }});
      const context = canvas.getContext('2d');
      context.fillStyle = 'red';
      context.fillRect(0, 0, {width}, {height});
      return canvas.toDataURL();
    }}""")
    return base64.b64decode(url.split(",")[1])


def choose(editor: Editor, label: str, content: bytes, type: str = "image/png") -> None:
    with editor.page.expect_file_chooser() as chooser:
        editor.button(label).click()
    chooser.value.set_files({"name": "mine", "mimeType": type, "buffer": content})
