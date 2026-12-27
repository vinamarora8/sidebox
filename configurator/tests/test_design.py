"""The catalog in design/, in a real browser, and whether each widget's design and code agree. It is
here because the other browser tests are."""

import ast
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

REPO = Path(__file__).parents[2]
PAGE = (REPO / "design/index.html").as_uri()
FOLDERS = REPO / "widgets"


# The widgets there are, and the ones in CATALOG by the name of their view. A widget is "rail" or
# "macro mic".
WIDGETS = """() => {
  const label = ({ type, id }) => (id ? `${type} ${id}` : type);
  const types = Object.keys(WIDGETS).filter((type) => type !== 'macro').map((type) => ({ type }));
  const macros = Object.keys(MACROS).map((id) => ({ type: 'macro', id }));
  const views = Object.entries(CATALOG)
    .map(([name, { states }]) => [name, Object.values(states).map((list) => list.map(label))]);
  return [[...types, ...macros].map(label), Object.fromEntries(views)];
}"""


class Catalog:
    def __init__(self, page: Page) -> None:
        self.page = page
        self.errors: list[str] = []
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.goto(PAGE)

    def open(self, name: str) -> None:
        """Open a widget's own view."""
        self.page.goto("about:blank")  # otherwise only the end of the address changes
        self.page.goto(f"{PAGE}#{name}")

    def state(self, name: str):
        return self.page.locator("figure").filter(has=self.page.get_by_text(name, exact=True))

    @property
    def log(self):
        return self.page.locator("#log li")


@pytest.fixture
def catalog(page: Page):
    catalog = Catalog(page)
    yield catalog
    assert catalog.errors == []


def kind_of(widget: dict) -> str:
    return " ".join(filter(None, [widget["type"], widget.get("id")]))


def in_the_design(editor) -> dict[str, dict]:
    """Every widget as the editor has it: its `w` and `h`, and the names of its `settings`."""
    widgets = editor.page.evaluate("""() => [...libraryRows.values()].map(({ widget }) =>
      ({ ...widget, settings: rowsOf(widget).map(({ name }) => name) }))""")
    return {kind_of(widget): widget for widget in widgets}


def on_the_board() -> dict[str, dict]:
    """Every widget as its widget.c has it: its `w` and `h`, and the `folder` it's in."""
    widgets = {}
    for file in FOLDERS.glob("*/widget.c"):
        source = file.read_text()
        defines = dict(re.findall(r"^#define (\w+) +(\w+)", source, re.M))
        for body in re.findall(r"^const ui_widget_t \w+ = \{$(.*?)^\};", source, re.M | re.S):
            widget = {"w": "0", "h": "0"}  # what C makes of it if there is none
            for field, value in re.findall(r'\.(type|id|w|h) = "?(.+?)"?,', body):
                widget[field] = defines.get(value, value)
            widgets[kind_of(widget)] = widget | {"folder": file.parent}
    return widgets


def strings_in(file: Path) -> set:
    """Every string in a Python file. A docstring is a single one, so a name in it doesn't count."""
    nodes = ast.walk(ast.parse(file.read_text()))
    return {node.value for node in nodes if isinstance(node, ast.Constant)}


def assert_fonts_loaded(page: Page) -> None:
    # A broken @font-face rule can leave the font out of document.fonts altogether.
    fonts = page.evaluate("""async () => {
      await document.fonts.ready;
      return Object.fromEntries([...document.fonts].map(face => [face.family, face.status]));
    }""")
    for family in ("Inter Display", "Bebas Neue"):
        assert fonts.get(family) == "loaded", family


def test_catalog_loads_the_fonts(catalog) -> None:
    assert_fonts_loaded(catalog.page)


def test_editor_loads_the_fonts(open_editor) -> None:
    assert_fonts_loaded(open_editor().page)


def test_every_file_is_in_the_list(page: Page, catalog) -> None:
    listed = sorted(page.evaluate("WIDGET_FOLDERS"))
    # Only files: Git leaves a folder behind if there's still a __pycache__ in it
    folders = {file.parent.name for file in FOLDERS.glob("*/[!.]*") if file.is_file()}
    missing = [f"widgets/{name} isn't in design/list.js" for name in sorted(folders - {*listed})]
    assert not missing, "\n".join(missing)
    assert sorted(file.parent.name for file in FOLDERS.glob("*/design.js")) == listed
    assert sorted(file.parent.name for file in FOLDERS.glob("*/design.css")) == listed


def test_every_widget_is_as_big_on_the_board(open_editor) -> None:
    def sizes(widgets: dict[str, dict]) -> dict[str, str]:
        return {kind: f"{widget['w']}x{widget['h']}" for kind, widget in widgets.items()}

    design, board = sizes(in_the_design(open_editor())), sizes(on_the_board())
    wrong = [
        f"{kind}: {design.get(kind, 'missing')} in the design, "
        f"{board.get(kind, 'missing')} in widget.c"
        for kind in sorted(design.keys() | board.keys())
        if design.get(kind) != board.get(kind)
    ]
    assert not wrong, "\n".join(wrong)


def test_every_setting_is_in_the_provider(open_editor) -> None:
    """Or it would do nothing. One that only the provider knows is fine."""
    board = on_the_board()
    wrong = [
        f'{kind}: the setting "{name}" is in design.js, but not in provider.py'
        for kind, widget in in_the_design(open_editor()).items()
        for name in widget["settings"]
        if kind in board and name not in strings_in(board[kind]["folder"] / "provider.py")
    ]
    assert not wrong, "\n".join(wrong)


def test_first_page_has_one_of_each_widget(page: Page, catalog) -> None:
    widgets, _ = page.evaluate(WIDGETS)
    expect(page.locator(".widget")).to_have_count(len(widgets))
    for kind in {widget.split()[0] for widget in widgets}:
        count = sum(widget.split()[0] == kind for widget in widgets)
        expect(page.locator(f".widget.{kind}")).to_have_count(count)
    expect(page.locator(".widget .on, .muted, .idle")).to_have_count(0)  # all in their normal state


def test_every_state_is_in_a_view(page: Page, catalog) -> None:
    widgets, views = page.evaluate(WIDGETS)
    assert {widget for states in views.values() for state in states for widget in state} == {
        *widgets
    }
    for name, states in views.items():
        catalog.open(name)
        expect(page.locator("figure")).to_have_count(len(states))
        expect(page.locator(".widget")).to_have_count(sum(len(state) for state in states))


def test_to_a_view_and_back(page: Page, catalog) -> None:
    page.locator(".mute button").click()
    page.get_by_role("link", name="Volume").click()
    expect(catalog.state("34% to 66%").locator(".rail:not(.muted)")).to_be_visible()  # starts over
    page.get_by_role("link", name="All widgets").click()
    expect(page.locator(".player")).to_have_count(1)


def test_touch_only_changes_its_own_state(catalog) -> None:
    catalog.open("volume")
    touched = catalog.state("34% to 66%")
    touched.get_by_role("button", name="Mute").click()
    expect(touched.locator(".rail.muted")).to_be_visible()  # the two have one volume
    expect(catalog.state("under 34%").locator(".rail:not(.muted)")).to_be_visible()
    expect(catalog.log).to_have_text(['volume.mute {"muted":true}'])


@pytest.mark.parametrize("view", ["", "volume"])
@pytest.mark.parametrize(("x", "y"), [(-23, 300), (124, 300), (50, -23), (50, 544)])
def test_rail_can_be_touched_around_it(page: Page, catalog, view: str, x: int, y: int) -> None:
    """As far as on the board (.rail-zone in design.css), which is further than its background."""
    page.set_viewport_size({"width": 1280, "height": 1300})  # so that everything is in view
    catalog.open(view)
    rail = page.locator(".rail").first
    box = rail.bounding_box()
    page.mouse.move(box["x"] + x, box["y"] + y)
    page.mouse.down()
    page.mouse.move(box["x"] + x, box["y"] + y - 53.2)  # a tenth of its height
    page.mouse.up()
    expect(catalog.log).to_have_text(['volume.set {"level":72}'])


@pytest.mark.parametrize(
    ("state", "log"),
    [("playing", "none yet: touch something"), ("controls on the art", "spotify.play_pause")],
)
def test_tap_on_the_art_only_with_its_controls_on(page: Page, catalog, state, log) -> None:
    catalog.open("player")
    art = catalog.state(state).locator(".art")
    art.scroll_into_view_if_needed()
    box = art.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(catalog.log).to_have_text([re.compile(f"^{log}")])


# --- Volume button ------------------------------------------------------------------------------


class VolumeButton:
    """The one in a state of its view. `y` is from the middle of the button."""

    def __init__(self, catalog: Catalog, state: str) -> None:
        catalog.page.set_viewport_size({"width": 1280, "height": 1600})  # so that all are in view
        catalog.open("volume")
        self.mouse = catalog.page.mouse
        self.figure = catalog.state(state)
        self.slider = self.figure.locator(".volume-slider")
        box = self.figure.locator(".volume").bounding_box()
        self.x, self.y = box["x"] + 56, box["y"] + 56

    def press(self, y: float = 0) -> None:
        self.mouse.move(self.x, self.y + y)
        self.mouse.down()

    def drag(self, y: float, x: float = 0) -> None:
        self.mouse.move(self.x + x, self.y + y, steps=8)

    def tap(self, y: float = 0) -> None:
        self.press(y)
        self.mouse.up()


NOTHING = ["none yet: touch something"]


def test_volume_button_tap(catalog) -> None:
    button = VolumeButton(catalog, "34% to 66%")
    button.tap()
    expect(button.figure.locator(".rail.muted")).to_be_visible()  # they have one volume
    button.tap()
    expect(catalog.log).to_have_text(['volume.mute {"muted":true}', 'volume.mute {"muted":false}'])
    expect(button.slider).to_be_hidden()


def test_volume_button_drag(catalog) -> None:
    button = VolumeButton(catalog, "muted")
    button.press()
    button.drag(-7)
    expect(button.slider).to_be_hidden()
    button.drag(-8)
    expect(button.slider).to_be_visible()
    expect(catalog.log).to_have_text(NOTHING)  # it doesn't start with a jump
    button.drag(-8 - 39.2)  # a tenth of the slider
    expect(catalog.log).to_have_text(['volume.set {"level":72}'])
    expect(button.figure.locator(".muted")).to_have_count(0)
    button.mouse.up()
    expect(button.slider).to_be_hidden()  # soon, since it was one go


def test_volume_button_while_its_slider_closes(page: Page, catalog) -> None:
    """It's the button that's touched then: after a drag from it, the slider closes soon again."""
    button = VolumeButton(catalog, "34% to 66%")
    slowly = ".volume:not(.open) .volume-slider { transition-duration: 5s !important; }"
    page.add_style_tag(content=slowly)
    button.press()
    button.drag(-8 - 39.2)
    button.mouse.up()
    opened = button.figure.locator(".volume.open")
    expect(opened).to_have_count(0)
    expect(button.slider).to_be_visible()
    button.press()
    button.drag(8 + 39.2)
    button.mouse.up()
    expect(catalog.log).to_have_text(['volume.set {"level":62}'])  # from 72
    expect(opened).to_have_count(0, timeout=1500)


def test_volume_button_hold(page: Page, catalog) -> None:
    button = VolumeButton(catalog, "34% to 66%")
    button.press()
    expect(button.slider).to_be_visible()
    button.mouse.up()
    expect(catalog.log).to_have_text(NOTHING)
    page.wait_for_timeout(1000)
    expect(button.slider).to_be_visible()
    button.tap(-100)  # on the slider, outside of the button
    expect(catalog.log).to_have_text(['volume.mute {"muted":true}'])
    expect(button.slider).to_be_hidden(timeout=4000)


def test_touch_around_the_slider_only_closes_it(catalog) -> None:
    button = VolumeButton(catalog, "34% to 66%")
    button.press()
    expect(button.slider).to_be_visible()
    button.mouse.up()
    catalog.state("67% and up").locator(".mute button").click()
    expect(button.slider).to_be_hidden()
    expect(catalog.log).to_have_text(NOTHING)
    expect(catalog.state("open").locator(".volume-slider")).to_be_visible()  # until it's touched


@pytest.mark.parametrize(
    ("state", "above"), [("open", 280), ("open in the middle", 140), ("open at the top", 0)]
)
def test_slider_goes_where_there_is_room(catalog, state: str, above: int) -> None:
    """Like a panel on the board, with a piece of the screen behind all of it."""
    button = VolumeButton(catalog, state)
    slider, piece = button.slider.bounding_box(), button.figure.locator(".piece").bounding_box()
    assert button.y - 56 - slider["y"] == above
    assert [slider["y"] - piece["y"], piece["height"]] == [8, 392 + 16]
    expect(button.figure.locator(".btn")).to_have_css("opacity", "0")  # it's under the slider


# --- Pages --------------------------------------------------------------------------------------


@pytest.fixture
def pages(page: Page, catalog):
    page.set_viewport_size({"width": 1280, "height": 960})
    catalog.open("pages")
    return page.locator(".pages")


def swipe(pages, start: tuple[int, int], dx: int, dy: int = 0) -> None:
    box, mouse = pages.bounding_box(), pages.page.mouse
    x, y = box["x"] + start[0], box["y"] + start[1]
    mouse.move(x, y)
    mouse.down()
    mouse.move(x + dx, y + dy, steps=8)
    mouse.up()


def expect_page(pages, number: int) -> None:
    """It has landed, and the dots say so."""
    expect(pages.locator(".strip")).to_have_css(
        "transform", f"matrix(1, 0, 0, 1, {-720 * number}, 0)"
    )
    on = pages.locator(".dots i").evaluate_all("(all) => all.map((dot) => dot.className)")
    assert on == ["on" if i == number else "" for i in range(3)]


EMPTY = (430, 570)  # between two widgets on the first page


def test_first_page_has_a_link_to_the_pages(page: Page, catalog) -> None:
    page.get_by_role("link", name="Pages").click()
    expect_page(page.locator(".pages"), 0)


def test_swipe_to_a_page_and_back(pages) -> None:
    swipe(pages, EMPTY, -300)
    expect_page(pages, 1)
    swipe(pages, EMPTY, -300)
    expect_page(pages, 2)
    swipe(pages, EMPTY, -300)  # there's nothing after it
    expect_page(pages, 2)
    swipe(pages, EMPTY, 250)
    expect_page(pages, 1)


def test_swipe_up_and_down_stays(pages) -> None:
    swipe(pages, EMPTY, -300, -400)
    expect_page(pages, 0)


@pytest.mark.parametrize("start", [(556, 228), (640, 640)], ids=["play", "slack"])
def test_swipe_from_a_button_does_not_press_it(catalog, pages, start) -> None:
    swipe(pages, start, -300)
    expect_page(pages, 1)
    expect(pages.locator(".btn.pressed")).to_have_count(0)
    expect(catalog.log).to_have_text(["none yet: touch something"])


@pytest.mark.parametrize(
    ("start", "action"),
    [((400, 150), "spotify.next"), ((600, 312), "spotify.seek"), ((80, 300), "volume.set")],
    ids=["art", "seek", "rail"],
)
def test_own_drags_stay_on_the_page(page: Page, catalog, pages, start, action) -> None:
    page.evaluate("players[0].artControls = true; render()")
    swipe(pages, start, -220, -60)
    expect_page(pages, 0)
    expect(catalog.log).to_have_text([re.compile(f"^{re.escape(action)}")])


def test_art_without_controls_turns_the_page(page: Page, catalog, pages) -> None:
    box = pages.bounding_box()
    page.mouse.click(box["x"] + 300, box["y"] + 150)
    swipe(pages, (400, 150), -220)
    expect_page(pages, 1)
    expect(catalog.log).to_have_text(["none yet: touch something"])


def test_player_without_a_song_has_no_art_behind_it(catalog) -> None:
    catalog.open("player")
    player = catalog.state("nothing loaded")
    art = player.locator(".backdrop")
    expect(art).to_have_css("background-image", "none")
    player.locator(".play").click()  # opens Spotify
    expect(art).not_to_have_css("background-image", "none")


def test_slider_over_the_other_widgets_on_a_page(page: Page, catalog, pages) -> None:
    """The finger that opened it doesn't turn the page anymore, and neither does the next one."""
    swipe(pages, EMPTY, -300)
    expect_page(pages, 1)
    slider = pages.locator(".volume-slider")
    box = pages.locator(".volume").bounding_box()
    page.mouse.move(box["x"] + 56, box["y"] + 56)
    page.mouse.down()
    expect(slider).to_be_visible()
    page.mouse.move(box["x"] + 300, box["y"] + 56, steps=8)
    page.mouse.up()
    assert slider.bounding_box()["y"] - pages.bounding_box()["y"] == 94  # over the clock
    swipe(pages, (430, 570), -300)
    expect(slider).to_be_hidden()
    expect_page(pages, 1)
    expect(catalog.log).to_have_text(NOTHING)
