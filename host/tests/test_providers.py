"""How the providers are found."""

import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sidebox_host.app import ALL
from sidebox_host.providers import WIDGETS, Provider, find

PACKAGE = "found_by_tests"
IMPORT = "from sidebox_host.providers.base import Provider\n"


def test_every_file_is_one_provider():
    folders = sorted(file.parent.name for file in WIDGETS.glob("*/provider.py"))
    assert folders
    assert [provider.__module__ for provider in ALL] == [f"widgets.{f}.provider" for f in folders]


def test_names_are_unique():
    """Actions go by them: "chat.open" is for the provider named "chat"."""
    names = [provider.name for provider in ALL]
    assert all(names)
    assert sorted(names) == sorted(set(names))


@pytest.fixture
def find_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[..., list[type[Provider]]]]:
    """Finds the providers in a folder of widgets, each with this code as its provider.py."""
    widgets = tmp_path / PACKAGE
    monkeypatch.syspath_prepend(tmp_path)

    def find_in(**providers: str) -> list[type[Provider]]:
        for feature, code in providers.items():
            (widgets / feature).mkdir(parents=True)
            (widgets / feature / "provider.py").write_text(IMPORT + code)
        return find(widgets)

    yield find_in
    for name in [name for name in sys.modules if name.split(".")[0] == PACKAGE]:
        del sys.modules[name]


def test_found_by_the_name_of_their_folder(find_in):
    found = find_in(mail="class A(Provider): ...", chat="class B(Provider): ...")
    assert [provider.__name__ for provider in found] == ["B", "A"]


def test_only_where_its_defined(find_in):
    found = find_in(
        chat="class Chat(Provider): ...",
        mail=f"from {PACKAGE}.chat.provider import Chat\nclass Mail(Chat): ...",
        helpers="class NotAProvider: ...",
    )
    assert [provider.__name__ for provider in found] == ["Chat", "Mail"]


def test_folder_without_one(find_in, tmp_path):
    """The board's part of a widget can be there first."""
    (tmp_path / PACKAGE / "mail").mkdir(parents=True)
    found = find_in(chat="class Chat(Provider): ...")
    assert [provider.__name__ for provider in found] == ["Chat"]


def test_broken_one_isnt_skipped(find_in):
    with pytest.raises(ModuleNotFoundError, match="not_installed"):
        find_in(chat="import not_installed")
