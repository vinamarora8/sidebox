import json
from pathlib import Path

from sidebox_host.app import all_choices
from sidebox_host.choices import ChoicesFile
from sidebox_host.providers.base import Provider

LAB = {"value": "T1", "label": "Café"}


class Chat(Provider):
    def __init__(self) -> None:
        self.choices = {"chat": [LAB]}


def test_only_written_when_different(tmp_path: Path):
    file = tmp_path / "sidebox" / "choices.json"
    providers = [Provider(), chat := Chat()]
    choices = ChoicesFile(file)
    choices.update(all_choices(providers))
    assert json.loads(file.read_text()) == {"chat": [LAB]}
    file.unlink()
    choices.update(all_choices(providers))
    assert not file.exists()
    chat.choices = {"chat": []}
    choices.update(all_choices(providers))
    assert json.loads(file.read_text()) == {"chat": []}


def test_folder_that_cant_be_written(tmp_path: Path, caplog):
    tmp_path.chmod(0o500)
    choices = ChoicesFile(tmp_path / "choices.json")
    for _ in range(2):
        choices.update({"chat": [LAB]})
    tmp_path.chmod(0o700)
    assert len(caplog.records) == 1
