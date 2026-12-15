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
    if grep -E 'warning: ' "$LOG" | grep -E '(^|/)(ui|sim|firmware/main)/'; then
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
for scene in playing paused long idle waiting fonts muted no_volume macros_on; do
    $SIM --scene "$scene" --screenshot "sim/build/screens/$scene.png" >/dev/null
    echo "  $scene"
done
$SIM --touch 570,438,200,0 --screenshot sim/build/screens/pressed.png >/dev/null
echo "  pressed (play/pause held down)"
$SIM --time 2026-12-14T15:34:59 --wait 550 --screenshot sim/build/screens/minute.png >/dev/null
echo "  minute (3:34 -> 3:35, only the last digit is rolling in)"
$SIM --time 2026-12-14T09:59:59 --wait 550 --screenshot sim/build/screens/hour.png >/dev/null
echo "  hour (9:59 -> 10:00, every digit is rolling in)"
$SIM --drag 80,400,80,267,200,400,0 --screenshot sim/build/screens/dragging.png >/dev/null
echo "  dragging (volume rail held, up by a quarter)"
$SIM --touch 570,438,80,80 --screenshot sim/build/screens/pausing.png >/dev/null
echo "  pausing (the play icon is popping in, the art is dimming)"
$SIM --touch 658,438,80,64 --screenshot sim/build/screens/next.png >/dev/null
echo "  next (the new track is coming in from the right)"
$SIM --tap 658,438 --touch 482,438,80,64 --screenshot sim/build/screens/prev.png >/dev/null
echo "  prev (the new track is coming in from the left)"
$SIM --scene ending --wait 364 --screenshot sim/build/screens/ending.png >/dev/null
echo "  ending (the track ended on its own: like next, but no icon moves)"

step "Simulator: touch tests"
# The actions the UI sends during a simulator run, space separated
actions() {
    $SIM "$@" --screenshot sim/build/screens/touch.png | sed -n 's/^action: //p' | paste -sd ' ' -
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
expect "play/pause button" "spotify.play_pause" --tap 570,438
expect "edge of a button" "spotify.play_pause" --touch 615,438,200,240
expect "second tap while the button springs back" "spotify.play_pause spotify.play_pause" \
    --touch 570,438,48,48 --touch 570,438,48,240
expect "prev + next buttons" "spotify.prev spotify.next" --tap 482,438 --tap 658,438
expect "next again while its icon is still moving" "spotify.next spotify.next" \
    --touch 658,438,48,48 --touch 658,438,48,240
expect "tap on art" "spotify.play_pause" --tap 290,360
expect "swipe art left" "spotify.next" --swipe 400,360,180,360
expect "swipe art right" "spotify.prev" --swipe 180,360,400,360
expect "small wobble on art is a tap" "spotify.play_pause" --swipe 290,360,319,364
expect "short drag on art is a skip" "spotify.next" --swipe 290,360,259,364
expect "swipe that ends off the art" "spotify.next" --swipe 180,360,20,360
expect "drag off a button cancels" "" --swipe 570,438,570,330
expect "drag off a button and back" "spotify.play_pause" \
    --drag 570,438,570,330,200,0,0 --drag 570,330,570,438,200
expect "small wobble off a button's edge is a tap" "spotify.play_pause" --swipe 570,483,570,498
expect "drag from one button to the next" "" --swipe 570,438,658,438
expect "drag from a button onto the art" "" --swipe 570,438,290,360
expect "drag from mute onto the volume rail" "" --swipe 80,640,80,400
expect "drag off the art, not sideways" "" --swipe 290,360,290,560
expect "tap on the art's edge while the title slides in over it" \
    "spotify.next spotify.prev spotify.play_pause" \
    --tap 658,438 --touch 482,438,80,32 --touch 412,300,16,240
expect "tap on title does nothing" "" --tap 500,250
expect "nothing playing: no controls" "" --scene idle --tap 570,438
expect "helper not running: no controls" "" --scene waiting --tap 570,438 --tap 220,640

# Volume: the rail is 532px tall, and the fake Mac starts at 62
expect "tap on the rail does nothing" "" --tap 80,300
expect "drag up a quarter of the rail" "volume.set level=87" --drag 80,400,80,267,0
expect "drag down a quarter, left of the rail" "volume.set level=37" --drag 8,267,8,400,0
expect "drag past the top" "volume.set level=100" --drag 80,560,80,10,0
expect "mute button" "volume.mute muted=true" --tap 80,640
expect "mute button again, right away" "volume.mute muted=true volume.mute muted=false" \
    --touch 80,640,48,48 --touch 80,640,48,240
expect "muted: tap on the rail does nothing" "volume.mute muted=false" \
    --scene muted --tap 80,300 --tap 80,640
expect "muted: moving the level unmutes" "volume.set level=87 volume.mute muted=true" \
    --scene muted --drag 80,400,80,267,0 --tap 80,640
expect "no volume control: no volume controls" "" \
    --scene no_volume --drag 80,400,80,267,200 --tap 80,640
expect "helper not running: no volume controls" "" \
    --scene waiting --drag 80,400,80,267,200 --tap 80,640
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
expect_slow_drag "slow drag is throttled" 12 --drag 80,100,80,366,1000
expect_slow_drag "volume changes on the Mac don't move a held rail" 87 \
    --scene volume_keys --drag 80,400,80,267,1000

# Macros
expect "microphone: on and off again" \
    'macro.run id="mic" on=true macro.run id="mic" on=false' --tap 220,640 --tap 220,640
expect "microphone again, right away" 'macro.run id="mic" on=true macro.run id="mic" on=false' \
    --touch 220,640,48,48 --touch 220,640,48,240
expect "microphone and do not disturb, already on" \
    'macro.run id="mic" on=false macro.run id="focus" on=false' \
    --scene macros_on --tap 220,640 --tap 360,640
expect "screenshot and lock" 'macro.run id="screenshot" macro.run id="lock"' \
    --tap 500,640 --tap 640,640
expect "no do not disturb on the Mac: its button does nothing" 'macro.run id="mic" on=true' \
    --scene no_focus --tap 360,640 --tap 220,640
expect "macros work with nothing playing" 'macro.run id="lock"' --scene idle --tap 640,640
expect "drag from one macro to the next" "" --swipe 500,640,640,640

step "Firmware: build"
if ! command -v idf.py >/dev/null; then
    [[ -f ~/esp/esp-idf/export.sh ]] || fail "ESP-IDF not found (see README: Setup)"
    . ~/esp/esp-idf/export.sh >/dev/null 2>&1
fi
build idf.py -C firmware build
grep 'binary size' "$LOG" | sed 's/^/  /'

printf '\n\033[32mAll checks passed.\033[0m\n'
