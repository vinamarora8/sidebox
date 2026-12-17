#!/usr/bin/env bash
# Build the Mac app and its tests (mac.swift), and run them. Nothing ends up in ~/Applications.
set -euo pipefail
cd "$(dirname "$0")/../.."

DIR=$(mktemp -d)
trap 'rm -rf "${DIR:?}"' EXIT

configurator/mac/build.sh "$DIR"
xcrun swiftc -swift-version 6 -target "$(uname -m)-apple-macosx26.0" -o "$DIR/test" \
    configurator/tests/mac.swift \
    configurator/mac/{Editor,EditorWindow,TitleBar,Look,Commands,LayoutFile,Images,Connection}.swift
CODE=0
"$DIR/test" "$DIR/Sidebox.app" | tee "$DIR/log" || CODE=$?
# macOS can end an app without an error, so the exit code isn't enough
if ! grep -qE '^(FAIL|mac: all passed)' "$DIR/log"; then
    echo "FAIL: the tests ended early, with exit code $CODE"
    exit 1
fi
exit $CODE
