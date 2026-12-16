"""The catalog in design/, in a real browser. It is here because the other browser tests are."""

import re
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
    expect(catalog.state("50% and up").locator(".rail:not(.muted)")).to_be_visible()  # starts over
    page.get_by_role("link", name="All widgets").click()
    expect(page.locator(".player")).to_have_count(1)


def test_touch_only_changes_its_own_state(catalog) -> None:
    catalog.open("volume")
    touched = catalog.state("50% and up")
    touched.get_by_role("button", name="Mute", exact=True).click()
    expect(touched.locator(".rail.muted")).to_be_visible()  # they have one volume
    expect(catalog.state("under 50%").locator(".rail:not(.muted)")).to_be_visible()
    expect(catalog.log).to_have_text(['volume.mute {"muted":true}'])


@pytest.mark.parametrize("view", ["", "volume"])
@pytest.mark.parametrize(("x", "y"), [(-23, 300), (124, 300), (50, -23), (50, 544)])
def test_rail_can_be_touched_around_it(page: Page, catalog, view: str, x: int, y: int) -> None:
    """As far as on the board (.rail-zone in volume.css), which is further than its background."""
    page.set_viewport_size({"width": 1280, "height": 1300})  # so that everything is in view
    catalog.open(view)
    rail = page.locator(".rail").first
    box = rail.bounding_box()
    page.mouse.move(box["x"] + x, box["y"] + y)
    page.mouse.down()
    page.mouse.move(box["x"] + x, box["y"] + y - 53.2)  # a tenth of its height
    page.mouse.up()
    expect(catalog.log).to_have_text(['volume.set {"level":72}'])


class VolumeButton:
    """The volume button in one of the states of its view. Positions are from its middle."""

    def __init__(self, catalog: Catalog, state: str) -> None:
        catalog.page.set_viewport_size({"width": 1280, "height": 1500})  # so that all are in view
        catalog.open("volume")
        self.mouse = catalog.page.mouse
        self.figure = catalog.state(state)
        self.widget = self.figure.locator(".volume")
        self.slider = self.figure.locator(".volume-slider")
        box = self.widget.bounding_box()
        self.middle = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def press(self, y: float = 0) -> None:
        self.mouse.move(self.middle[0], self.middle[1] + y)
        self.mouse.down()

    def move(self, y: float, x: float = 0) -> None:
        self.mouse.move(self.middle[0] + x, self.middle[1] + y, steps=10)

    def tap(self, y: float = 0) -> None:
        self.press(y)
        self.mouse.up()

    def expect_open(self, is_open: bool = True, timeout: float = 1000) -> None:
        is_class = re.compile(r"\bopen\b")
        if is_open:
            expect(self.widget).to_have_class(is_class, timeout=timeout)
        else:
            expect(self.widget).not_to_have_class(is_class, timeout=timeout)


def test_volume_button_tap(catalog) -> None:
    button = VolumeButton(catalog, "50% and up")
    button.tap()
    button.expect_open(False)
    expect(button.figure.locator(".rail.muted")).to_be_visible()
    button.tap()
    expect(catalog.log).to_have_text(['volume.mute {"muted":true}', 'volume.mute {"muted":false}'])


def test_volume_button_drag(page: Page, catalog) -> None:
    button = VolumeButton(catalog, "muted")
    button.press()
    button.move(-7)
    button.expect_open(False)
    button.move(-8)
    button.expect_open()
    expect(catalog.log).to_have_text(["none yet: touch something"])  # no jump at the start
    button.move(-8 - 39.2)  # a tenth of the slider
    expect(catalog.log).to_have_text(['volume.set {"level":72}'])
    expect(button.figure.locator(".muted")).to_have_count(0)
    page.mouse.up()
    button.expect_open(False)  # quickly, since it was one go


def test_volume_button_hold(page: Page, catalog) -> None:
    button = VolumeButton(catalog, "50% and up")
    button.press()
    button.expect_open()
    page.mouse.up()
    expect(catalog.log).to_have_text(["none yet: touch something"])
    page.wait_for_timeout(1000)
    button.expect_open()
    button.tap(-200)  # on the open slider, outside the button
    expect(catalog.log).to_have_text(['volume.mute {"muted":true}'])
    button.expect_open(False, timeout=4000)


def test_volume_button_drag_off_cancels(page: Page, catalog) -> None:
    button = VolumeButton(catalog, "50% and up")
    button.press()
    button.move(0, x=90)
    page.wait_for_timeout(500)
    button.expect_open(False)
    page.mouse.up()
    expect(catalog.log).to_have_text(["none yet: touch something"])


def test_volume_button_closes_with_a_touch_elsewhere(catalog) -> None:
    button = VolumeButton(catalog, "50% and up")
    button.press()
    button.expect_open()
    button.mouse.up()
    button.figure.locator(".rail").click()
    button.expect_open(False)
    expect(catalog.log).to_have_text(["none yet: touch something"])
    expect(catalog.state("open").locator(".volume.open")).to_be_visible()  # that's another screen


@pytest.mark.parametrize(("state", "away", "level"), [("open", -1, 8), ("open down", 1, 95)])
def test_volume_button_opens_away_from_the_edge(catalog, state: str, away: int, level: int) -> None:
    """The slider fits on the piece of screen behind it, and the icon is where it was."""
    button = VolumeButton(catalog, state)
    piece, slider = (
        button.figure.locator(selector).bounding_box() for selector in (".piece", ".volume-slider")
    )
    assert slider["height"] == 392
    assert [slider["y"] - piece["y"], piece["height"]] == [8, 392 + 16]
    icon = button.figure.locator(".speaker").bounding_box()
    assert icon["y"] + icon["height"] / 2 == button.middle[1]
    assert (slider["y"] + 196 - button.middle[1]) * away == 140
    button.press()
    button.move(-39.2)  # up is louder, whichever way it opened
    button.mouse.up()
    expect(catalog.log).to_contain_text(['volume.set {"level":7'])


def test_volume_button_drag_that_runs_out_of_screen(page: Page, catalog) -> None:
    """There are 80px below its middle in the bottom row, however far the mouse goes."""
    button = VolumeButton(catalog, "50% and up")
    button.press()
    button.move(300)
    expect(catalog.log).to_have_text(['volume.set {"level":44}'])
    page.mouse.up()
    page.wait_for_timeout(1500)
    button.expect_open()  # to grab it again, further up
    button.press(-200)
    button.move(0)
    button.mouse.up()
    expect(catalog.log).to_have_text(['volume.set {"level":0}'])


def test_player_without_a_song_has_no_art_behind_it(catalog) -> None:
    catalog.open("player")
    player = catalog.state("nothing loaded")
    art = player.locator(".backdrop")
    expect(art).to_have_css("background-image", "none")
    player.locator(".play").click()  # opens Spotify
    expect(art).not_to_have_css("background-image", "none")
