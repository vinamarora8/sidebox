#!/usr/bin/env bash
# Build the Mac app and its tests (mac.swift), and run them. Nothing ends up in ~/Applications.
set -euo pipefail
cd "$(dirname "$0")/../.."

DIR=$(mktemp -d)
trap 'rm -rf "${DIR:?}"' EXIT

configurator/mac/build.sh "$DIR"
APP="$DIR/Sidebox.app"
RESOURCES="$APP/Contents/Resources"
# No checkout, activated environment, uv, or user packages. Importing doesn't open the port.
env -i HOME="$DIR" "$RESOURCES/python/bin/python3" -I -B - "$PWD" <<'PYTHON'
import hashlib
import importlib.metadata
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from sidebox_host import app, flash, update
from sidebox_host.providers import find
from widgets.slack.icons import MARK

root = Path(sys.prefix).parent
assert update.LOGIN_ITEM == root / "host/login-item.sh" and update.LOGIN_ITEM.is_file()
assert update.IMAGE == root / "firmware/build/sidebox.bin"
digest = update.image_hash(update.read_image(update.IMAGE))
elf = Path(sys.argv[1]) / "firmware/build/sidebox.elf"
assert digest == hashlib.sha256(elf.read_bytes()).hexdigest()
assert digest == (root / "firmware/hash").read_text().strip()
files = json.loads((flash.BUILD / flash.PLAN).read_text())["flash_files"].values()
assert len(files) == 4 and all((flash.BUILD / file).is_file() for file in files)
subprocess.run([*flash.ESPTOOL, "version"], env={}, check=True, stdout=subprocess.DEVNULL)
assert MARK.is_file()
providers = find()
assert providers == app.ALL
assert len(providers) == len(list(Path(sys.argv[1]).glob("widgets/*/provider.py"))) > 0
assert (root / "LICENSE").is_file()
licenses = (root / "THIRD_PARTY_LICENSES.txt").read_text()
packages = [package.name for package in importlib.metadata.distributions()]
assert packages
for name in ("InterDisplay", "openssl", "FreeRTOS", "newlib", "lvgl", "FatFs", *packages):
    assert name.lower() in licenses.lower(), f"no license for {name}"
assert not any(importlib.util.find_spec(name) for name in ("pytest", "ruff", "playwright"))
PYTHON
if LC_ALL=C grep -arFl "$PWD" "$APP"; then echo "Checkout path in bundle"; exit 1; fi
xcrun swiftc -swift-version 6 -target "$(uname -m)-apple-macosx26.0" -o "$DIR/test" \
    -import-objc-header configurator/mac/Job.h configurator/tests/mac.swift \
    configurator/mac/{Editor,EditorWindow,TitleBar,Look,Commands,LayoutFile,Images,Connection,Helper,Firmware,Setup,Spotify}.swift
CODE=0
"$DIR/test" "$DIR/Sidebox.app" | tee "$DIR/log" || CODE=$?
# macOS can end an app without an error, so the exit code isn't enough
if ! grep -qE '^(FAIL|mac: all passed)' "$DIR/log"; then
    echo "FAIL: the tests ended early, with exit code $CODE"
    exit 1
fi
codesign --verify --deep --strict "$APP"
exit $CODE
