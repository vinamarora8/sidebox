"""The catalog in design/, in a real browser. It is here because the other browser tests are."""

from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

PAGE = (Path(__file__).parents[2] / "design/index.html").as_uri()


@pytest.fixture
def errors(page: Page):
    """Opens the page, and checks that nothing went wrong on it in the end."""
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(PAGE)
    yield errors
    assert errors == []


def state(page: Page, widget: str, name: str):
    return page.locator(f"#{widget} figure").filter(has=page.get_by_text(name, exact=True))


def test_has_every_widget(page: Page, errors) -> None:
    there_are, shown = page.evaluate("""() => {
      const name = ({ type, id }) => (id ? `${type} ${id}` : type);
      const macros = Object.keys(MACROS).map((id) => ({ type: 'macro', id }));
      const widgets = [...Object.keys(WIDGETS).map((type) => ({ type })), ...macros];
      const states = Object.values(CATALOG).flatMap(({ states }) => Object.values(states).flat());
      return [widgets.map(name).filter((it) => it !== 'macro'), states.map(name)];
    }""")
    assert set(shown) == set(there_are)
    expect(page.locator(".widget")).to_have_count(len(shown))


def test_address_shows_one_widget(page: Page, errors) -> None:
    sections = page.locator("main > section:visible")
    everything = sections.count()
    page.goto(f"{PAGE}#player")
    expect(sections).to_have_count(1)
    expect(sections).to_have_id("player")
    page.get_by_role("link", name="Show all").click()
    expect(sections).to_have_count(everything)


def test_touch_only_changes_its_own_state(page: Page, errors) -> None:
    touched = state(page, "volume", "50% and up")
    touched.get_by_role("button", name="Mute").click()
    expect(touched.locator(".rail.muted")).to_be_visible()  # the two have one volume
    expect(state(page, "volume", "under 50%").locator(".rail:not(.muted)")).to_be_visible()
    expect(page.locator("#log li")).to_have_text(['volume.mute {"muted":true}'])


def test_player_without_a_song_has_no_art_behind_it(page: Page, errors) -> None:
    player = state(page, "player", "nothing loaded")
    art = player.locator(".backdrop")
    expect(art).to_have_css("background-image", "none")
    player.locator(".play").click()  # opens Spotify
    expect(art).not_to_have_css("background-image", "none")
