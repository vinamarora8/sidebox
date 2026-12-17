"""The Slack button: scenes, touches and copies."""

import pytest

# These two have different settings
SLACKS = "--layout widgets/slack/layouts/slack.json"
SLACKS_SWAPPED = "--layout widgets/slack/layouts/slack-swapped.json"
ICONS = "--layout widgets/slack/layouts/icons.json"
# Each has another one's workspace
ICONS_CHANGED = "--layout widgets/slack/layouts/icons-changed.json"

SCENES = {
    # Two Slack buttons: all workspaces on the left, one on the right
    "slack_playing": f"--scene playing {SLACKS}",
    "slack_inbox_full": f"--scene inbox_full {SLACKS}",
    "slack_inbox_empty": f"--scene inbox_empty {SLACKS}",
    # Three Slack buttons: two with the icon of their workspace, one without a workspace
    "icons": ICONS,
    # The icon grows along with the button
    "icon_pressed": f"{ICONS} --touch 220,360,200,0",
}


@pytest.mark.parametrize("name", SCENES)
def test_scene(sim, name):
    sim.save_scene(name, SCENES[name])


def test_two_buttons_say_which_one_it_was(sim):
    assert sim.actions(f"{SLACKS} --tap 500,360 --tap 220,360") == [
        'slack.open widget="slack-2"',
        'slack.open widget="slack"',
    ]


def test_buttons_with_an_icon(sim):
    assert sim.actions(f"{ICONS} --tap 220,360 --tap 360,360") == [
        'slack.open widget="slack"',
        'slack.open widget="slack-2"',
    ]


def test_drag_off_the_button_cancels(sim):
    assert sim.actions(f"{SLACKS} --swipe 220,360,220,260") == []


def test_tap_on_the_badge(sim):
    assert sim.actions(f"{SLACKS} --tap 258,322") == ['slack.open widget="slack"']


def test_two_buttons_have_their_own_badge(sim):
    """It shows when they trade places."""
    sim.assert_different(
        f"{SLACKS} --wait 400 {SLACKS_SWAPPED} --wait 400",
        f"{SLACKS} --wait 400 {SLACKS} --wait 400",
    )


def test_two_buttons_have_their_own_icon(sim):
    """Without badges, so that only the icons can look different."""
    sim.assert_different(
        f"--scene inbox_empty {ICONS} --wait 400",
        f"--scene inbox_empty {ICONS_CHANGED} --wait 400",
    )


def test_a_button_follows_its_workspace(sim):
    """One gets another icon, one its first, and one goes back to Slack's logo."""
    sim.assert_same(
        f"{ICONS_CHANGED} --wait 400 {ICONS} --wait 400",
        f"{ICONS} --wait 400 {ICONS} --wait 400",
    )
