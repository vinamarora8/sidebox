"""The catalog in design/, in a real browser. It is here because the other browser tests are."""

from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

PAGE = (Path(__file__).parents[2] / "design/index.html").as_uri()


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


def test_every_file_is_in_the_list(page: Page, catalog) -> None:
    widgets = Path(__file__).parents[2] / "widgets"
    listed = sorted(page.evaluate("WIDGET_FOLDERS"))
    assert sorted(file.parent.name for file in widgets.glob("*/design.js")) == listed
    assert sorted(file.parent.name for file in widgets.glob("*/design.css")) == listed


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


def test_player_without_a_song_has_no_art_behind_it(catalog) -> None:
    catalog.open("player")
    player = catalog.state("nothing loaded")
    art = player.locator(".backdrop")
    expect(art).to_have_css("background-image", "none")
    player.locator(".play").click()  # opens Spotify
    expect(art).not_to_have_css("background-image", "none")
