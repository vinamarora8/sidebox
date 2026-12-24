"""Numbers that are written down in several languages, and have to be the same in all of them."""

import math
import re
from ast import literal_eval
from pathlib import Path

import pytest

REPO = Path(__file__).parents[2]

# `#define NAME 1`, `NAME = 1` or `const NAME = 1;`. It can also be a product, like 32 * 1024
NUMBER = r"-?[\d.]+"
CONSTANT = re.compile(
    r"^(?:#define |const )?([A-Z][A-Z\d_]*)(?: +| = )"
    rf"\(?({NUMBER}(?: \* {NUMBER})*)\)?;?(?: +(?://|#).*)?$",
    re.M,
)

# Each with every file it's in, and its name there
SHARED = [
    [
        ("ui/pager.h", "MAX_PAGES"),
        ("host/sidebox_host/layout_file.py", "MAX_PAGES"),
        ("configurator/pages.js", "MAX_PAGES"),
    ],
    [
        ("firmware/main/proto.h", "PROTO_JSON_MAX_LEN"),
        ("host/sidebox_host/protocol.py", "MAX_JSON_LEN"),
    ],
    [
        ("ui/backdrop.c", "BACKDROP_SIDE"),
        ("host/sidebox_host/backdrop.py", "BACKDROP_SIDE"),
    ],
]


def numbers(file: str) -> dict[str, float]:
    """The constants in a file that are numbers."""
    found = CONSTANT.findall((REPO / file).read_text())
    return {name: math.prod(map(literal_eval, value.split(" * "))) for name, value in found}


def defines(file: str, name: str) -> bool:
    """Whether it has this constant, also if numbers() can't read it."""
    definition = rf"^\s*(?:#\s*define\s+{name}\b|{name}\s*(?::|=(?!=)))"
    return re.search(definition, (REPO / file).read_text(), re.M) is not None


def shared_in_widgets() -> list[list[tuple[str, str]]]:
    """Every constant that a widget's folder has both in C and in Python."""
    shared = []
    for folder in sorted((REPO / "widgets").glob("*/")):
        files = [str(file.relative_to(REPO)) for file in sorted(folder.glob("*.*"))]
        c = {file: numbers(file) for file in files if file.endswith(".c")}
        python = {
            file: numbers(file)
            for file in files
            if file.endswith(".py") and not Path(file).name.startswith("test_")
        }
        for name in sorted(set().union(*c.values()) & set().union(*python.values())):
            shared.append([(file, name) for file in (*c, *python) if defines(file, name)])
    return shared


@pytest.mark.parametrize(
    "places", SHARED + shared_in_widgets(), ids=lambda places: ":".join(places[0])
)
def test_same_everywhere(places: list[tuple[str, str]]) -> None:
    found = {f"{name} in {file}": numbers(file).get(name) for file, name in places}
    assert None not in found.values() and len({*found.values()}) == 1, "\n" + "\n".join(
        f"{place}: {'no number found' if value is None else value}"
        for place, value in found.items()
    )
