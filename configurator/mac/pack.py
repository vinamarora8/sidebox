"""Pack the helper in Sidebox.app. Run with the standalone Python that goes into the app."""

import hashlib
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CONTENTS = Path(sys.argv[1])
RESOURCES = CONTENTS / "Resources"
PYTHON = RESOURCES / "python"
LABEL = "local.sidebox.host"


def runtime() -> None:
    source = Path(sys.base_prefix)
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    (PYTHON / "bin").mkdir(parents=True)
    shutil.copy(sys.executable, PYTHON / "bin/python3")
    library = PYTHON / "lib" / version
    shutil.copytree(
        source / "lib" / version,
        library,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "site-packages", "ensurepip"),
    )
    for dylib in (source / "lib").glob("*.dylib"):
        shutil.copy(dylib, PYTHON / "lib")

    # uv puts the install path into both of these. The interpreter already uses @rpath.
    lib = PYTHON / "lib" / f"lib{version}.dylib"
    subprocess.run(["install_name_tool", "-id", f"@rpath/{lib.name}", lib], check=True)
    for config in library.glob("_sysconfigdata_*.py"):
        config.write_text(config.read_text().replace(str(source), "/install"))

    install_packages(library / "site-packages")
    for file in PYTHON.rglob("*"):
        if file.is_file() and (file.suffix in {".so", ".dylib"} or file.name == "python3"):
            subprocess.run(
                ["codesign", "--force", "--sign", "-", file], check=True, stderr=subprocess.PIPE
            )


def install_packages(packages: Path) -> None:
    requirements = subprocess.check_output(
        ["uv", "export", "--locked", "--no-default-groups", "--no-emit-project"],
        cwd=REPO / "host",
    )
    # Signing must never change a hard link into uv's cache.
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--python",
            sys.executable,
            "--target",
            packages,
            "--link-mode",
            "copy",
            "--no-compile-bytecode",
            "--require-hashes",
            "-r",
            "-",
        ],
        input=requirements,
        check=True,
    )
    # Entry points (e.g. numpy's f2py) have absolute paths in their shebangs.
    shutil.rmtree(packages / "bin", ignore_errors=True)
    (packages / "sidebox.pth").write_text("../../../../host\n../../../..\n")


def helper() -> None:
    host = RESOURCES / "host"
    shutil.copytree(
        REPO / "host/sidebox_host",
        host / "sidebox_host",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".*"),
    )
    shutil.copy(REPO / "host/login-item.sh", host)
    for folder in (REPO / "widgets").iterdir():
        for file in folder.glob("*.*"):
            if file.suffix in {".py", ".png"} and not file.name.startswith("test_"):
                target = RESOURCES / "widgets" / folder.name
                target.mkdir(parents=True, exist_ok=True)
                shutil.copy(file, target)


def agent() -> None:
    job = {
        "Label": LABEL,
        "BundleProgram": "Contents/Resources/python/bin/python3",
        "ProgramArguments": ["python3", "-I", "-B", "-u", "-m", "sidebox_host.agent"],
        "KeepAlive": True,
    }
    # The page and widget designs aren't here yet. Compare with launchd's copy of the argument
    # even after the app on disk has been replaced.
    digest = hashlib.sha256(plistlib.dumps(job))
    for name in ("python", "host", "widgets"):
        for file in sorted((RESOURCES / name).rglob("*")):
            if file.is_file():
                digest.update(str(file.relative_to(RESOURCES)).encode() + b"\0")
                digest.update(hashlib.sha256(file.read_bytes()).digest())
    job["ProgramArguments"].append(digest.hexdigest())
    directory = CONTENTS / "Library/LaunchAgents"
    directory.mkdir(parents=True)
    (directory / f"{LABEL}.plist").write_bytes(plistlib.dumps(job))


runtime()
helper()
agent()
