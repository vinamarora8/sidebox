"""Reading and saving the layout file the way the Mac app does: with Apple's Python, which is older
than the helper's."""

import json
import subprocess
from pathlib import Path

import pytest
from sidebox_host.layout_file import DEFAULT, LayoutError, load, message, parse, to_text

HOST = Path(__file__).parents[1]
DEFAULT_LAYOUT = json.loads(DEFAULT.read_text())
CLOCK = {"type": "clock", "x": 24, "y": 24, "w": 252, "h": 182}


def run(command: str, file: Path, layout: object = None) -> subprocess.CompletedProcess:
    # The same as in configurator/mac/LayoutFile.swift
    python = ["/usr/bin/python3", "-E", "-s", "-S", "-B", "-m", "sidebox_host.layout_file"]
    return subprocess.run(
        [*python, command, file], input=json.dumps(layout), cwd=HOST, capture_output=True, text=True
    )


@pytest.fixture
def file(tmp_path: Path) -> Path:
    return tmp_path / "sidebox" / "layout.json"


def test_read(file: Path):
    assert json.loads(run("read", file).stdout) == {
        "layout": DEFAULT_LAYOUT,
        "defaultLayout": DEFAULT_LAYOUT,
    }
    file.parent.mkdir()
    layout = {"widgets": [CLOCK], "unknown": [1, {"a": None}]}
    file.write_text(json.dumps(layout))
    assert json.loads(run("read", file).stdout)["layout"] == layout

    file.write_text(json.dumps({"widgets": [CLOCK, CLOCK]}))
    assert json.loads(run("read", file).stdout) == {
        "error": 'two widgets are named "clock": give one of them another "name"',
        "defaultLayout": DEFAULT_LAYOUT,
    }


def test_read_shows_names_as_they_are_in_the_file(file: Path):
    """The app saves what it reads, so one that's filled in here would end up in the file."""
    file.parent.mkdir()
    layout = {"widgets": [CLOCK, {**CLOCK, "name": "clock-2", "y": 234}]}
    file.write_text(json.dumps(layout))
    assert json.loads(run("read", file).stdout)["layout"] == layout


def test_save(file: Path):
    layout = {"theme": "é", "widgets": [CLOCK]}
    assert run("save", file, layout).returncode == 0
    assert load(file) == layout
    assert list(file.parent.iterdir()) == [file]  # nothing left behind


def test_save_keeps_the_file_if_the_layout_has_a_mistake(file: Path):
    run("save", file, {"widgets": [CLOCK]})
    failed = run("save", file, {"widgets": [{**CLOCK, "x": 24.5}]})
    assert failed.returncode != 0
    assert failed.stderr.startswith("not a widget with a type")
    assert load(file) == {"widgets": [CLOCK]}


def test_save_follows_a_link(file: Path, tmp_path: Path):
    file.parent.mkdir()
    file.symlink_to(tmp_path / "dotfiles.json")
    run("save", file, {"widgets": [CLOCK]})
    assert file.is_symlink()
    assert load(tmp_path / "dotfiles.json") == {"widgets": [CLOCK]}


def test_saved_files_look_like_the_default_one():
    assert to_text(DEFAULT_LAYOUT) == DEFAULT.read_text()
    assert json.loads(to_text({"widgets": []})) == {"widgets": []}


def test_background_stays_on_the_mac(file: Path):
    layout = {"widgets": [], "background": {"artwork": False, "color": "#Fa401a"}}
    assert run("save", file, layout).returncode == 0
    assert load(file) == layout
    assert "background" not in message(layout)


@pytest.mark.parametrize(
    "background",
    [
        None,
        [],
        {"artwork": 1},
        {"artwork": "false"},
        {"color": 123456},
        {"color": "123456"},
        {"color": "#aabbcg"},
        {"color": "#12345678"},
    ],
)
def test_invalid_background(background):
    with pytest.raises(LayoutError, match="background"):
        parse(json.dumps({"widgets": [], "background": background}).encode())
