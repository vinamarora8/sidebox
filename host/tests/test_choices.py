"""The file that tells the Mac app what a setting can be set to.

The app's side of it is in configurator/tests/mac.swift.
"""

import json
from pathlib import Path

import pytest
from sidebox_host.app import all_choices
from sidebox_host.choices import ChoicesFile
from sidebox_host.providers.base import Provider

CAFE = {"chat": {"room": [{"value": "R1", "label": "Café"}]}}
NONE = {"chat": {"room": []}}


class Chat(Provider):
    choices = CAFE


@pytest.fixture
def file(tmp_path: Path) -> Path:
    return tmp_path / "sidebox" / "choices.json"


def test_only_written_when_different(file: Path):
    choices = ChoicesFile(file)
    choices.update(all_choices([Provider(), Chat()]))
    assert json.loads(file.read_text()) == CAFE
    assert list(file.parent.iterdir()) == [file]  # nothing left behind
    file.unlink()
    choices.update(all_choices([Provider(), Chat()]))
    assert not file.exists()
    choices.update(NONE)
    assert json.loads(file.read_text()) == NONE


def test_file_from_an_older_helper(file: Path):
    ChoicesFile(file).update(CAFE)
    ChoicesFile(file).update({})
    assert json.loads(file.read_text()) == {}


def test_folder_that_cant_be_written(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    (tmp_path / "file").touch()
    choices = ChoicesFile(tmp_path / "file" / "choices.json")
    for _ in range(2):
        choices.update(CAFE)
    assert len(caplog.records) == 1
