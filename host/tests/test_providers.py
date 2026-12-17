"""How the providers are found."""

import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sidebox_host import providers
from sidebox_host.providers import ALL, Provider, find

PACKAGE = "found_by_tests"
IMPORT = "from sidebox_host.providers.base import Provider\n"


def test_every_file_is_one_provider():
    """Named after its file, so that "chat.open" is for chat.py. That also keeps names unique."""
    files = {file.stem for file in Path(providers.__file__).parent.glob("*.py")}
    assert [provider.name for provider in ALL] == sorted(files - {"__init__", "base"})


@pytest.fixture
def find_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[..., list[type[Provider]]]]:
    """Finds the providers in a package with these modules."""
    folder = tmp_path / PACKAGE
    folder.mkdir()
    monkeypatch.syspath_prepend(tmp_path)

    def find_in(**modules: str) -> list[type[Provider]]:
        for name, code in modules.items():
            (folder / f"{name}.py").write_text(IMPORT + code)
        return find([str(folder)], PACKAGE)

    yield find_in
    for name in [name for name in sys.modules if name.split(".")[0] == PACKAGE]:
        del sys.modules[name]


def test_found_by_the_name_of_their_module(find_in):
    found = find_in(mail="class A(Provider): ...", chat="class B(Provider): ...")
    assert [provider.__name__ for provider in found] == ["B", "A"]


def test_only_where_its_defined(find_in):
    found = find_in(
        chat="class Chat(Provider): ...",
        mail=f"from {PACKAGE}.chat import Chat\nclass Mail(Chat): ...",
        helpers="class NotAProvider: ...",
    )
    assert [provider.__name__ for provider in found] == ["Chat", "Mail"]


def test_broken_module_isnt_skipped(find_in):
    with pytest.raises(ModuleNotFoundError, match="not_installed"):
        find_in(chat="import not_installed")
