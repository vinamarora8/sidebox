#!/usr/bin/env bash
# Run before pushing, unless only .md files changed. Everything must pass.
#
#   tools/check.sh          lint + format, all tests, firmware build
#   tools/check.sh --fix    apply ruff, swift-format and clang-format fixes first
#
# There are no tests in here, only the commands that run them. While working, run just the ones for
# what you're changing.
set -euo pipefail
cd "$(dirname "$0")/.."

FIX=0
[[ "${1:-}" == "--fix" ]] && FIX=1

step() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
fail() { printf '\033[31mFAIL: %s\033[0m\n' "$*"; exit 1; }

LOGS=$(mktemp -d)
trap 'rm -rf "${LOGS:?}"' EXIT

ruff() { uv run --project host ruff "$@" --config host/pyproject.toml; }
PY_FILES="host tools configurator sim widgets"
SWIFT_FILES=$(git ls-files -co --exclude-standard 'configurator/*.swift')
C_FILES=$(git ls-files -co --exclude-standard 'ui/*.[ch]' 'widgets/*.[ch]' 'firmware/main/*.[ch]' 'sim/main.c' 'sim/fake.h' 'sim/image.[ch]' 'sim/memory.[ch]')

step "Lint and format"
if ((FIX)); then
    ruff check --fix $PY_FILES
    ruff format $PY_FILES
    xcrun swift-format format --in-place $SWIFT_FILES
    clang-format -i $C_FILES
fi
ruff check $PY_FILES
ruff format --check $PY_FILES
xcrun swift-format lint --strict $SWIFT_FILES
clang-format --dry-run --Werror $C_FILES

step "Helper"
uv run --project host pytest --quiet host/tests

step "Editor: making room, the Mac app, and page tests in WebKit"
# Side by side, since each takes a few seconds
osascript -l JavaScript configurator/tests/room.js >"$LOGS/room" 2>&1 &
ROOM_PID=$!
configurator/tests/mac.sh >"$LOGS/mac" 2>&1 &
MAC_PID=$!
browser() { uv run --project host --group browser "$@"; }
# Does nothing if it's already there. GC would delete the browsers of other projects
PLAYWRIGHT_SKIP_BROWSER_GC=1 browser playwright install webkit
browser pytest --quiet configurator/tests
wait $ROOM_PID || { cat "$LOGS/room"; fail "making room"; }
cat "$LOGS/room"
wait $MAC_PID || { cat "$LOGS/mac"; fail "the Mac app"; }
tail -1 "$LOGS/mac"

step "Simulator"
uv run --project host pytest --quiet sim/tests

step "Firmware: build"
if ! command -v idf.py >/dev/null; then
    [[ -f ~/esp/esp-idf/export.sh ]] || fail "ESP-IDF not found (see README: Setup)"
    . ~/esp/esp-idf/export.sh >/dev/null 2>&1
fi
if ! idf.py -C firmware build >"$LOGS/firmware" 2>&1; then
    grep -E 'error' "$LOGS/firmware" | head -20
    fail "the firmware doesn't build"
fi
# LVGL has a widgets/ folder too
if grep -E 'warning: ' "$LOGS/firmware" | grep -v managed_components/ | grep -E '(^|/)(ui|widgets|firmware/main)/'; then
    fail "warnings in our code"
fi
grep 'binary size' "$LOGS/firmware" | sed 's/^/  /'

printf '\n\033[32mAll checks passed.\033[0m\n'
