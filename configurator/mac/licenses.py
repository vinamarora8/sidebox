"""Print the licenses of everything in Sidebox.app that others made. Run with the app's own Python.

    licenses.py <the app's Resources> <the firmware's build folder>

The firmware's are found by going from what was linked into it back to the source files. So a new
component is in here by itself, and one that's only downloaded isn't. The build fails if something
comes without a license.

licenses/ has the texts that are missing from what we bundle: python.txt is Doc/license.rst of
CPython 3.14, which also covers most of the libraries inside Python, and the rest are from the
projects themselves. Check them when build.sh moves to another version of Python.
"""

import json
import re
import subprocess
import sys
from collections import defaultdict
from collections.abc import Iterator
from importlib.metadata import distributions
from pathlib import Path

TEXTS = Path(__file__).parent / "licenses"
# What's inside the Python that uv installs. SQLite and XZ don't ask for a notice
IN_PYTHON = ("python", "bzip2", "libuuid", "tcl-tk", "zstd")

# Not picolibc's: ESP-IDF can use it instead of newlib, but we don't
LICENSE_FILE = re.compile(r"(licen[sc]e|copying(?!\.picolibc)|notice)", re.IGNORECASE)
# Older packages have it right in .dist-info
PACKAGE_LICENSE = re.compile(r"\.dist-info/(licenses/|licen[sc]e[^/]*$)", re.IGNORECASE)
COMMENT = re.compile(r"/\*.*?\*/|(?:^//[^\n]*\n)+", re.DOTALL | re.MULTILINE)
LICENSE_COMMENT = re.compile(r"Redistribution|Permission is hereby|Permission to use")
# In the linker's map: "esp-idf/heap/libheap.a(tlsf.c.obj)"
LINKED = re.compile(r"^(\S+\.a)\((\S+)\)", re.MULTILINE)

License = tuple[str, str]  # whose it is, and the text


def fonts(resources: Path) -> Iterator[License]:
    for file in sorted((resources / "design/fonts").glob("*.txt")):
        yield file.stem, file.read_text()


def python(resources: Path) -> Iterator[License]:
    for name in IN_PYTHON:
        yield name, (TEXTS / f"{name}.txt").read_text()
    [packages] = resources.glob("python/lib/python*/site-packages")
    for package in sorted(distributions(path=[str(packages)]), key=lambda package: package.name):
        files = [file for file in package.files or [] if PACKAGE_LICENSE.search(str(file))]
        for file in files:
            name = str(file).split(".dist-info/")[1].removeprefix("licenses/")
            yield f"{package.name}/{name}", file.read_text(encoding="utf-8")
        if not files:
            own = TEXTS / f"{package.name}.txt"
            if not own.is_file():
                sys.exit(f"error: {package.name} has no license. Add it as {own}")
            yield package.name, own.read_text()


class Firmware:
    def __init__(self, build: Path) -> None:
        project = json.loads((build / "project_description.json").read_text())
        self.build = build
        self.idf = Path(project["idf_path"])
        self.components = Path(project["project_path"]) / "managed_components"
        self.compiler = Path(project["c_compiler"]).resolve().parents[1]

    def licenses(self) -> Iterator[License]:
        # Says who wrote which part of ESP-IDF, also where a source file only names its license
        yield "esp-idf/COPYRIGHT.rst", (self.idf / "docs/en/COPYRIGHT.rst").read_text()
        objects = self.linked()
        sources = {file for file in objects.values() if self.root(file)}
        files = set()
        for source in sources:
            found = set(self.license_files(source))
            if not found:
                sys.exit(f"error: no license found for {source}, which is in the firmware")
            files |= found
        for file in sorted(files):
            yield self.name(file), file.read_text(errors="replace")

        # Some parts only have their license at the top of the file, e.g. FatFs
        for file in sorted(sources | self.headers(set(objects))):
            if file.suffix == ".a":
                continue
            for comment in COMMENT.findall(file.read_text(errors="replace")):
                if LICENSE_COMMENT.search(comment):
                    yield self.name(file), plain(comment)

    def linked(self) -> dict[str, Path]:
        """The objects in the firmware, and the source file of each. A library that came without its
        source stands for itself."""
        sources = defaultdict(dict)
        for command in json.loads((self.build / "compile_commands.json").read_text()):
            output = Path(command["directory"], command["output"]).relative_to(self.build)
            folder = str(output).split("/CMakeFiles/")[0]
            sources[folder, output.name][str(output)] = Path(command["file"]).resolve()

        objects = {}
        linker_map = (self.build / "sidebox.map").read_text()
        for archive, member in LINKED.findall(linker_map.split("\nDiscarded input sections")[0]):
            path = Path(archive)
            if not path.is_absolute():
                found = sources[str(path.parent), member]
                if not found:
                    sys.exit(f"error: no source found for {member} in {archive}")
                objects |= found
            # The compiler's own libraries are fine: ESP-IDF has the license of its C library
            # (newlib), and GCC's have an exception for what's built with it
            elif not path.resolve().is_relative_to(self.compiler):
                objects[archive] = path.resolve()
        if not objects:
            sys.exit("error: nothing found in the firmware's linker map")
        return objects

    def headers(self, objects: set[str]) -> set[Path]:
        cache = (self.build / "CMakeCache.txt").read_text()
        ninja = re.search(r"^CMAKE_MAKE_PROGRAM:\w+=(.+)$", cache, re.MULTILINE)[1]
        lines = subprocess.check_output([ninja, "-C", self.build, "-t", "deps"], text=True)
        headers = set()
        wanted = False
        for line in lines.splitlines():
            if line.startswith(" "):
                if wanted:
                    headers.add((self.build / line.strip()).resolve())
            else:
                wanted = line.split(":")[0] in objects
        return {file for file in headers if self.root(file)}

    def root(self, file: Path) -> Path | None:
        """The folder of components with this file. None if it's ours or the compiler's."""
        for root in (self.components, self.idf):
            if file.is_relative_to(root):
                return root
        return None

    def license_files(self, source: Path) -> Iterator[Path]:
        root = self.root(source)
        for folder in source.parents:
            for file in folder.iterdir():
                if LICENSE_FILE.match(file.name) and file.is_file():
                    yield file
            if folder == root:
                return

    def name(self, file: Path) -> str:
        name = str(file.relative_to(self.root(file)))
        return name if file.is_relative_to(self.components) else f"esp-idf/{name}"


def plain(comment: str) -> str:
    """A comment's text, without what makes it a comment."""
    lines = [re.sub(r"^\s*(/\*+|//+|\*+(?!/))?", "", line) for line in comment.splitlines()]
    return "\n".join(line.replace("*/", "").rstrip() for line in lines)


def write(title: str, licenses: Iterator[License]) -> None:
    """Print each text once, below the names of everything that it goes for."""
    names = defaultdict(list)
    texts = {}
    for name, text in licenses:
        words = " ".join(text.split())
        texts.setdefault(words, text)
        names[words].append(name)
    print(f"{'=' * 80}\n{title}\n{'=' * 80}\n")
    for words, text in texts.items():
        print("\n".join(dict.fromkeys(names[words])))
        print(f"{'-' * 80}\n{text.strip()}\n\n")


def main() -> None:
    resources, build = (Path(arg).resolve() for arg in sys.argv[1:])
    print("Sidebox includes software and fonts that others made. These are their licenses.\n")
    write("Fonts, in the app and the firmware", fonts(resources))
    write("Python and its packages, in the app", python(resources))
    write("The firmware", Firmware(build).licenses())


main()
