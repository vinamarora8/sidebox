"""Every feature on the Mac side. A new provider is only its file in here: it's found by itself."""

import importlib
import pkgutil
from collections.abc import Iterable

from sidebox_host.providers.base import Provider


def find(path: Iterable[str], package: str) -> list[type[Provider]]:
    """The providers that a package's modules define, in the order of the modules' names. A module
    that can't be imported raises: if it were skipped, its widgets would just stay empty."""
    found = []
    for name in sorted(info.name for info in pkgutil.iter_modules(path)):
        module = importlib.import_module(f"{package}.{name}")
        found += [
            each
            for each in vars(module).values()
            if isinstance(each, type)
            and issubclass(each, Provider)
            and each is not Provider
            and each.__module__ == module.__name__  # not one that it only imports
        ]
    return found


# Don't rely on the order: a provider has to work before and after any other
ALL = find(__path__, __name__)
