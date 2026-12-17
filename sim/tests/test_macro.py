"""The macro buttons: scenes, touches and copies."""

import pytest
from simulator import FLIPPED, pair

LOCKS = pair("macro-lock")
MICS = pair("macro-mic")

SCENES = {"macros_on": "--scene macros_on"}


@pytest.mark.parametrize("name", SCENES)
def test_scene(sim, name):
    sim.save_scene(name, SCENES[name])


def test_microphone_on_and_off_again(sim):
    assert sim.actions("--tap 220,640 --tap 220,640") == [
        'macro.run id="mic" on=true',
        'macro.run id="mic" on=false',
    ]


def test_microphone_again_right_away(sim):
    assert sim.actions("--touch 220,640,48,48 --touch 220,640,48,240") == [
        'macro.run id="mic" on=true',
        'macro.run id="mic" on=false',
    ]


def test_microphone_and_keep_awake_already_on(sim):
    assert sim.actions("--scene macros_on --tap 220,640 --tap 360,640") == [
        'macro.run id="mic" on=false',
        'macro.run id="awake" on=false',
    ]


def test_screenshot(sim):
    assert sim.actions("--tap 500,640") == ['macro.run id="screenshot"']


def test_no_microphone_so_its_button_does_nothing(sim):
    assert sim.actions("--scene no_mic --tap 220,640 --tap 360,640") == [
        'macro.run id="awake" on=true'
    ]


def test_macros_work_with_nothing_playing(sim):
    assert sim.actions("--scene idle --tap 500,640") == ['macro.run id="screenshot"']


def test_drag_from_one_macro_to_the_next(sim):
    assert sim.actions("--swipe 360,640,500,640") == []


def test_flipped(sim):
    assert sim.actions(f"{FLIPPED} --tap 500,80 --tap 360,80 --tap 220,80") == [
        'macro.run id="mic" on=true',
        'macro.run id="awake" on=true',
        'macro.run id="screenshot"',
    ]


def test_two_lock_buttons_both_work(sim):
    assert sim.actions(f"{LOCKS} --tap 80,80 --tap 640,640") == [
        'macro.run id="lock"',
        'macro.run id="lock" widget="lock-2"',
    ]


def test_two_microphone_buttons_know_what_the_other_did(sim):
    assert sim.actions(f"{MICS} --tap 80,80 --tap 640,640 --tap 80,80") == [
        'macro.run id="mic" on=true',
        'macro.run id="mic" on=false widget="mic-2"',
        'macro.run id="mic" on=true',
    ]


def test_two_microphone_buttons_stay_in_step(sim):
    sim.assert_same(f"{MICS} --tap 80,80 --wait 400", f"{MICS} --tap 640,640 --wait 400")
