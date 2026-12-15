#!/usr/bin/env bash
# Run before every commit (and before opening a PR). Everything must pass.
#
#   tools/check.sh          lint + format, simulator scenes + touch tests, firmware build
#   tools/check.sh --fix    apply ruff and clang-format fixes first
#
# Scene screenshots land in sim/build/screens/ for a visual check.
set -euo pipefail
cd "$(dirname "$0")/.."

FIX=0
[[ "${1:-}" == "--fix" ]] && FIX=1

step() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
fail() { printf '\033[31mFAIL: %s\033[0m\n' "$*"; exit 1; }

# Build with `$@`, logging to $LOG. Fails on errors, and on warnings in our own code.
LOG=$(mktemp)
trap 'rm -f "$LOG"' EXIT
build() {
    if ! "$@" >"$LOG" 2>&1; then
        grep -E 'error' "$LOG" | head -20
        fail "build failed: $*"
    fi
    if grep -E 'warning: ' "$LOG" | grep -E '(^|/)(ui|sim|firmware/main)/' | grep -v '_deps/'; then
        fail "warnings in our code"
    fi
}

ruff() { uv run --project host ruff "$@" --config host/pyproject.toml; }
PY_FILES="host tools"
C_FILES=$(git ls-files -co --exclude-standard 'ui/*.[ch]' 'ui/views/*.[ch]' 'firmware/main/*.[ch]' 'sim/main.c')

step "Python: ruff"
if ((FIX)); then
    ruff check --fix $PY_FILES
    ruff format $PY_FILES
fi
ruff check $PY_FILES
ruff format --check $PY_FILES

step "C: clang-format"
if ((FIX)); then
    clang-format -i $C_FILES
fi
clang-format --dry-run --Werror $C_FILES

step "Simulator: build"
build cmake -S sim -B sim/build -G Ninja
build cmake --build sim/build
SIM=sim/build/sidebox-sim

step "Simulator: scenes -> sim/build/screens/"
mkdir -p sim/build/screens
for scene in playing paused long idle waiting fonts; do
    $SIM --scene "$scene" --screenshot "sim/build/screens/$scene.png" >/dev/null
    echo "  $scene"
done
$SIM --touch 412,648,200,0 --screenshot sim/build/screens/pressed.png >/dev/null
echo "  pressed (play/pause held down)"
$SIM --time 2026-12-14T15:34:59 --wait 550 --screenshot sim/build/screens/minute.png >/dev/null
echo "  minute (3:34 -> 3:35, only the last digit is rolling in)"
$SIM --time 2026-12-14T09:59:59 --wait 550 --screenshot sim/build/screens/hour.png >/dev/null
echo "  hour (9:59 -> 10:00, every digit is rolling in)"

step "Simulator: touch tests"
# expect "<name>" "<actions the UI should send, space separated>" <sim args...>
expect() {
    local name=$1 want=$2
    shift 2
    local got
    got=$($SIM "$@" --screenshot sim/build/screens/touch.png | sed -n 's/^action: //p' | xargs)
    [[ "$got" == "$want" ]] || fail "$name: expected [$want], got [$got]"
    echo "  ok: $name"
}
expect "play/pause button" "spotify.play_pause" --tap 412,648
expect "edge of a button, which shrinks away from the finger" "spotify.play_pause" --touch 457,648,200,240
expect "second tap while the button springs back" "spotify.play_pause spotify.play_pause" \
    --touch 412,648,48,48 --touch 412,648,48,240
expect "prev + next buttons" "spotify.prev spotify.next" --tap 276,648 --tap 548,648
expect "tap on art" "spotify.play_pause" --tap 268,360
expect "swipe art left" "spotify.next" --swipe 388,360,148,360
expect "swipe art right" "spotify.prev" --swipe 148,360,388,360
expect "small wobble on art is a tap" "spotify.play_pause" --swipe 268,360,297,364
expect "short drag on art is a skip" "spotify.next" --swipe 268,360,237,364
expect "swipe that ends off the art" "spotify.next" --swipe 148,360,20,360
expect "tap on title does nothing" "" --tap 500,440
expect "nothing playing: no controls" "" --scene idle --tap 412,648
expect "helper not running: no controls" "" --scene waiting --tap 412,648

step "Firmware: build"
if ! command -v idf.py >/dev/null; then
    [[ -f ~/esp/esp-idf/export.sh ]] || fail "ESP-IDF not found (see README: Setup)"
    . ~/esp/esp-idf/export.sh >/dev/null 2>&1
fi
build idf.py -C firmware build
grep 'binary size' "$LOG" | sed 's/^/  /'

printf '\n\033[32mAll checks passed.\033[0m\n'
