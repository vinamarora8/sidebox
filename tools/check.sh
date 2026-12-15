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
for scene in playing paused long idle waiting fonts muted no_volume; do
    $SIM --scene "$scene" --screenshot "sim/build/screens/$scene.png" >/dev/null
    echo "  $scene"
done
$SIM --touch 412,648,200,0 --screenshot sim/build/screens/pressed.png >/dev/null
echo "  pressed (play/pause held down)"
$SIM --time 2026-12-14T15:34:59 --wait 550 --screenshot sim/build/screens/minute.png >/dev/null
echo "  minute (3:34 -> 3:35, only the last digit is rolling in)"
$SIM --time 2026-12-14T09:59:59 --wait 550 --screenshot sim/build/screens/hour.png >/dev/null
echo "  hour (9:59 -> 10:00, every digit is rolling in)"
$SIM --drag 62,400,62,258,200,400,0 --screenshot sim/build/screens/dragging.png >/dev/null
echo "  dragging (volume rail held, up by a quarter)"
$SIM --touch 412,648,80,80 --screenshot sim/build/screens/pausing.png >/dev/null
echo "  pausing (the play icon is popping in, the art is dimming)"
$SIM --touch 548,648,80,64 --screenshot sim/build/screens/next.png >/dev/null
echo "  next (the new track is coming in from the right)"
$SIM --tap 548,648 --touch 276,648,80,64 --screenshot sim/build/screens/prev.png >/dev/null
echo "  prev (the new track is coming in from the left)"
$SIM --scene ending --wait 364 --screenshot sim/build/screens/ending.png >/dev/null
echo "  ending (the track ended on its own: like next, but no icon moves)"

step "Simulator: touch tests"
# The actions the UI sends during a simulator run, space separated
actions() {
    $SIM "$@" --screenshot sim/build/screens/touch.png | sed -n 's/^action: //p' | xargs
}
# expect "<name>" "<actions the UI should send, space separated>" <sim args...>
expect() {
    local name=$1 want=$2
    shift 2
    local got
    got=$(actions "$@")
    [[ "$got" == "$want" ]] || fail "$name: expected [$want], got [$got]"
    echo "  ok: $name"
}
expect "play/pause button" "spotify.play_pause" --tap 412,648
expect "edge of a button, which shrinks away from the finger" "spotify.play_pause" --touch 457,648,200,240
expect "second tap while the button springs back" "spotify.play_pause spotify.play_pause" \
    --touch 412,648,48,48 --touch 412,648,48,240
expect "prev + next buttons" "spotify.prev spotify.next" --tap 276,648 --tap 548,648
expect "next again while its icon is still moving" "spotify.next spotify.next" \
    --touch 548,648,48,48 --touch 548,648,48,240
expect "tap on art" "spotify.play_pause" --tap 268,360
expect "swipe art left" "spotify.next" --swipe 388,360,148,360
expect "swipe art right" "spotify.prev" --swipe 148,360,388,360
expect "small wobble on art is a tap" "spotify.play_pause" --swipe 268,360,297,364
expect "short drag on art is a skip" "spotify.next" --swipe 268,360,237,364
expect "swipe that ends off the art" "spotify.next" --swipe 148,360,20,360
expect "drag off a button cancels" "" --swipe 412,648,412,540
expect "drag off a button and back" "spotify.play_pause" \
    --drag 412,648,412,540,200,0,0 --drag 412,540,412,648,200
expect "small wobble off a button's edge is a tap" "spotify.play_pause" --swipe 455,648,470,648
expect "drag from one button to the next" "" --swipe 412,648,548,648
expect "drag from a button onto the art" "" --swipe 412,648,268,360
expect "drag from mute onto the volume rail" "" --swipe 62,658,62,400
expect "drag off the art, not sideways" "" --swipe 268,360,268,560
expect "tap on the art's edge while the title slides in over it" \
    "spotify.next spotify.prev spotify.play_pause" \
    --tap 548,648 --touch 276,648,80,32 --touch 405,440,16,240
expect "tap on title does nothing" "" --tap 500,440
expect "nothing playing: no controls" "" --scene idle --tap 412,648
expect "helper not running: no controls" "" --scene waiting --tap 412,648

# Volume: the rail is 568px tall, and the fake Mac starts at 62
expect "tap on the rail does nothing" "" --tap 62,300
expect "drag up a quarter of the rail" "volume.set level=87" --drag 62,400,62,258,0
expect "drag down a quarter, left of the rail" "volume.set level=37" --drag 8,258,8,400,0
expect "drag past the top" "volume.set level=100" --drag 62,580,62,10,0
expect "mute button" "volume.mute muted=true" --tap 62,658
expect "mute button again, right away" "volume.mute muted=true volume.mute muted=false" \
    --touch 62,658,48,48 --touch 62,658,48,240
expect "muted: tap on the rail does nothing" "volume.mute muted=false" \
    --scene muted --tap 62,300 --tap 62,658
expect "muted: moving the level unmutes" "volume.set level=87 volume.mute muted=true" \
    --scene muted --drag 62,400,62,258,0 --tap 62,658
expect "no volume control: no volume controls" "" \
    --scene no_volume --drag 62,400,62,258,200 --tap 62,658
expect "helper not running: no volume controls" "" \
    --scene waiting --drag 62,400,62,258,200 --tap 62,658
# A slow drag (1s, ~60 touch samples) is throttled to ~10 volume.set, ending where it let go
# expect_slow_drag "<name>" <level the drag ends at> <sim args...>
expect_slow_drag() {
    local name=$1 level=$2
    shift 2
    local got n
    got=$(actions "$@")
    n=$(grep -o volume.set <<<"$got" | wc -l | xargs)
    [[ "$got" == *"volume.set level=$level" ]] && ((n >= 5 && n <= 14)) ||
        fail "$name: expected ~10 volume.set ending with level=$level, got [$got]"
    echo "  ok: $name ($n updates)"
}
expect_slow_drag "slow drag is throttled" 12 --drag 62,100,62,384,1000
expect_slow_drag "volume changes on the Mac don't move a held rail" 87 \
    --scene volume_keys --drag 62,400,62,258,1000

step "Firmware: build"
if ! command -v idf.py >/dev/null; then
    [[ -f ~/esp/esp-idf/export.sh ]] || fail "ESP-IDF not found (see README: Setup)"
    . ~/esp/esp-idf/export.sh >/dev/null 2>&1
fi
build idf.py -C firmware build
grep 'binary size' "$LOG" | sed 's/^/  /'

printf '\n\033[32mAll checks passed.\033[0m\n'
