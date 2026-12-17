"""Every feature on the Mac side: widgets/<feature>/provider.py. A new one is found by itself."""

import importlib
from pathlib import Path

from sidebox_host.providers.base import Provider

WIDGETS = Path(__file__).parents[3] / "widgets"


# Called by app.py and not in here: importing a provider also imports this module, which would then
# look for providers in one that has none yet
def find(folder: Path = WIDGETS) -> list[type[Provider]]:
    """The providers in the folders in here, in the order of the folders' names. One that can't be
    imported raises: if it were skipped, its widgets would just stay empty."""
    found = []
    for file in sorted(folder.glob("*/provider.py")):
        module = importlib.import_module(f"{folder.name}.{file.parent.name}.provider")
        found += [
            each
            for each in vars(module).values()
            if isinstance(each, type)
            and issubclass(each, Provider)
            and each is not Provider
            and each.__module__ == module.__name__  # not one that it only imports
        ]
    return found
