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

C_FILES=$(git ls-files -co --exclude-standard 'ui/*.[ch]' 'ui/views/*.[ch]' 'firmware/main/*.[ch]' 'sim/main.c')

step "Python (host/): ruff"
if ((FIX)); then
    uv run --project host ruff check --fix host
    uv run --project host ruff format host
fi
uv run --project host ruff check host
uv run --project host ruff format --check host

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
for scene in playing paused long idle waiting muted no_volume; do
    $SIM --scene "$scene" --screenshot "sim/build/screens/$scene.png" >/dev/null
    echo "  $scene"
done

step "Simulator: touch tests"
# The actions the UI sends during a simulator run, space separated
actions() {
    $SIM "$@" --screenshot sim/build/screens/touch.png | sed -n 's/^action: //p' | xargs
}
# expect "<name>" "<actions the UI should send>" <sim args...>
expect() {
    local name=$1 want=$2
    shift 2
    local got
    got=$(actions "$@")
    [[ "$got" == "$want" ]] || fail "$name: expected [$want], got [$got]"
    echo "  ok: $name"
}
# Now playing, right of the rail: art centered at 408,216, controls at y=624
expect "play/pause button" "spotify.play_pause" --tap 408,624
expect "prev + next buttons" "spotify.prev spotify.next" --tap 272,624 --tap 544,624
expect "tap on art" "spotify.play_pause" --tap 408,216
expect "swipe art left" "spotify.next" --swipe 548,216,268,216
expect "swipe art right" "spotify.prev" --swipe 268,216,548,216
expect "small wobble on art is a tap" "spotify.play_pause" --swipe 408,216,423,220
expect "tap on title does nothing" "" --tap 408,436
expect "nothing playing: no controls" "" --scene idle --tap 408,624
expect "helper not running: no controls" "" --scene waiting --tap 408,624

# Volume, in the rail at x=48: slider from y=36 (100) down to y=564 (0), mute button at y=624
expect "tap on volume slider" "volume.set level=50" --tap 48,300
expect "mute button" "volume.mute muted=true" --tap 48,624
expect "muted: mute button unmutes" "volume.mute muted=false" --scene muted --tap 48,624
expect "volume changes on the Mac don't move a held slider" "volume.set level=69" \
    --scene volume_keys --drag 48,300,48,200,0,1000
expect "no volume control: no volume controls" "" --scene no_volume --tap 48,300 --tap 48,624
expect "helper not running: no volume controls" "" --scene waiting --tap 48,300
# A slow drag (1s, ~60 touch samples) is throttled to ~10 volume.set, ending where it let go
got=$(actions --drag 48,540,48,20,1000)
n=$(grep -o volume.set <<<"$got" | wc -l | xargs)
[[ "$got" == *"volume.set level=100" ]] && ((n >= 5 && n <= 14)) ||
    fail "slow volume drag: expected ~10 volume.set ending with level=100, got [$got]"
echo "  ok: slow volume drag is throttled ($n updates)"

step "Firmware: build"
if ! command -v idf.py >/dev/null; then
    [[ -f ~/esp/esp-idf/export.sh ]] || fail "ESP-IDF not found (see README: Setup)"
    . ~/esp/esp-idf/export.sh >/dev/null 2>&1
fi
build idf.py -C firmware build
grep 'binary size' "$LOG" | sed 's/^/  /'

printf '\n\033[32mAll checks passed.\033[0m\n'
