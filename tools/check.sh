#!/usr/bin/env bash
# Run before pushing, unless only .md files changed. Everything must pass.
#
#   tools/check.sh          lint + format, helper, editor and Mac app tests, simulator scenes +
#                           touch tests, firmware build
#   tools/check.sh --fix    apply ruff, swift-format and clang-format fixes first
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
ROOM_LOG=$(mktemp)
MAC_LOG=$(mktemp)
MAC_DIR=$(mktemp -d) # not ~/Applications
trap 'rm -rf "$LOG" "$ROOM_LOG" "$MAC_LOG" "$MAC_DIR"' EXIT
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
PY_FILES="host tools configurator"
SWIFT_FILES=$(git ls-files -co --exclude-standard 'configurator/*.swift')
C_FILES=$(git ls-files -co --exclude-standard 'ui/*.[ch]' 'ui/widgets/*.[ch]' 'firmware/main/*.[ch]' 'sim/main.c' 'sim/fake.h' 'sim/image.[ch]' 'sim/memory.[ch]' 'sim/fakes/*.c')

step "Python: ruff"
if ((FIX)); then
    ruff check --fix $PY_FILES
    ruff format $PY_FILES
fi
ruff check $PY_FILES
ruff format --check $PY_FILES

step "Python: tests"
uv run --project host pytest --quiet host/tests

step "Swift: swift-format"
if ((FIX)); then
    xcrun swift-format format --in-place $SWIFT_FILES
fi
xcrun swift-format lint --strict $SWIFT_FILES

step "Editor: making room, the Mac app, and page tests in WebKit"
# Side by side, since each takes a few seconds
mac_app() {
    configurator/mac/build.sh "$MAC_DIR" &&
        xcrun swiftc -swift-version 6 -target "$(uname -m)-apple-macosx26.0" -o "$MAC_DIR/test" \
            configurator/tests/mac.swift configurator/mac/{Editor,EditorWindow,TitleBar,Look,Commands,LayoutFile,Images,Connection}.swift &&
        "$MAC_DIR/test" "$MAC_DIR/Sidebox.app"
}
mac_app >"$MAC_LOG" 2>&1 &
MAC_PID=$!
osascript -l JavaScript configurator/tests/room.js >"$ROOM_LOG" 2>&1 &
ROOM_PID=$!
browser() { uv run --project host --group browser "$@"; }
# Does nothing if it's already there. GC would delete the browsers of other projects
PLAYWRIGHT_SKIP_BROWSER_GC=1 browser playwright install webkit
browser pytest --quiet --disable-warnings --numprocesses 4 --browser webkit \
    configurator/tests
wait $ROOM_PID || { cat "$ROOM_LOG"; fail "making room"; }
cat "$ROOM_LOG"
wait $MAC_PID || { cat "$MAC_LOG"; fail "the Mac app"; }
tail -1 "$MAC_LOG"

step "C: clang-format"
if ((FIX)); then
    clang-format -i $C_FILES
fi
clang-format --dry-run --Werror $C_FILES

step "Simulator: build"
build cmake -S sim -B sim/build -G Ninja
build cmake --build sim/build
SIM=sim/build/sidebox-sim

SCREENS=sim/build/screens
mkdir -p $SCREENS

# Layouts. All of these can also be used in sim/tests/
DEFAULT="--layout host/sidebox_host/default_layout.json"
FLIPPED="--layout sim/layouts/flipped.json" # the default one, turned by 180 degrees
FEW="--layout sim/layouts/few.json"         # only the player and the lock button, both somewhere else
EMPTY="--layout sim/layouts/empty.json"
# One for each kind of widget, with two of it: player.json, macro-mic.json, ... They have the first
# one in the top left corner and `player-2` in the bottom right one, and the other way around in
# swapped/. The simulator makes them, so a new widget gets them too
PAIRS=sim/build/pairs
rm -rf $PAIRS
mkdir -p $PAIRS/swapped
$SIM --write-pairs $PAIRS

# screenshot "<scene>" "<what to look for, or nothing>" <sim args...>
screenshot() {
    local scene=$1 about=$2
    shift 2
    $SIM "$@" --screenshot "$SCREENS/$scene.png" >/dev/null
    echo "  $scene${about:+ ($about)}"
}
# The actions the UI sends during a simulator run, space separated
actions() {
    $SIM "$@" --screenshot $SCREENS/touch.png | sed -n 's/^action: //p' | paste -sd ' ' -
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
# expect_same "<name>" "<sim args>" "<sim args>": two runs that end on the same screen
expect_same() {
    $SIM $2 --screenshot $SCREENS/same-1.png >/dev/null
    $SIM $3 --screenshot $SCREENS/same-2.png >/dev/null
    cmp -s $SCREENS/same-1.png $SCREENS/same-2.png ||
        fail "$1: see $SCREENS/same-1.png and same-2.png"
    echo "  ok: $1"
}
# expect_different "<name>" "<sim args>" "<sim args>": two runs that don't
expect_different() {
    $SIM $2 --screenshot $SCREENS/different-1.png >/dev/null
    $SIM $3 --screenshot $SCREENS/different-2.png >/dev/null
    ! cmp -s $SCREENS/different-1.png $SCREENS/different-2.png ||
        fail "$1: both end on $SCREENS/different-1.png"
    echo "  ok: $1"
}

step "Simulator: the screen as a whole"
for scene in playing waiting fonts; do
    screenshot $scene "" --scene $scene
done
screenshot flipped "every widget somewhere else: the default layout, turned by 180 degrees" $FLIPPED

expect "helper not running: no controls" "" --scene waiting --tap 556,438 --tap 220,640
expect "helper not running: no volume controls" "" \
    --scene waiting --drag 80,400,80,267,200 --tap 80,640
expect "no layout yet: no controls" "" --scene no_layout --tap 556,438 --tap 220,640
expect_same "no layout yet: still waiting for the Mac" "--scene no_layout" "--scene waiting"
expect_same "data that came before the layout" \
    "--scene no_layout $DEFAULT --wait 700" "--scene playing $DEFAULT --wait 700"
# After 5s without a message
expect_same "new widgets are behind the waiting screen" \
    "--scene waiting $FLIPPED --wait 6000" "--scene waiting"

expect "flipped and back" "spotify.play_pause" \
    $FLIPPED --wait 100 $DEFAULT --tap 556,438
expect "few widgets: they work" 'spotify.play_pause macro.run id="lock"' \
    $FEW --tap 486,228 --tap 360,570
expect "few widgets: nothing where the others used to be" "" \
    $FEW --tap 556,438 --tap 290,420 --tap 640,640
expect "few widgets: no touches for the removed ones" "" \
    $FEW --drag 80,400,80,267,200 --tap 80,640 --tap 220,640 --tap 360,640 --tap 500,640
expect "unknown widgets are skipped" 'macro.run id="lock"' \
    --layout sim/layouts/unknown.json --tap 150,115 --tap 360,80 --tap 360,640 --tap 640,80
# In between two of the updates that the Mac sends every second, so those can't be what helps. But
# long enough for the clock's digits to roll in. The music is paused, because a new player moves its
# seek bar at other moments than the old one
expect_same "widgets that are removed and added again are up to date" \
    "--scene macros_on --tap 556,438 --wait 1080 $EMPTY $DEFAULT --wait 700" \
    "--scene macros_on --tap 556,438 --wait 1080 $DEFAULT $DEFAULT --wait 700"
# A new one would still be changing color
expect_same "a button that only moves isn't built again" \
    "--scene macros_on $FLIPPED $DEFAULT --wait 32" "--scene macros_on $DEFAULT $DEFAULT --wait 32"

# The layout changes while a finger is down (it never lifts in between: UP_MS is 0)
expect "held button moves away: no click" "spotify.play_pause" \
    --touch 556,438,200,0 $FLIPPED --touch 556,438,200,240 --tap 416,368
expect_same "held button moves away: not pressed anymore, with the finger still down" \
    "--touch 556,438,200,0 $FLIPPED --touch 556,438,400,0" "--wait 200 $FLIPPED --wait 400"
expect "held button becomes another widget: no touch for that one" "" \
    --touch 640,640,200,0 $FLIPPED --drag 640,640,640,500,200
expect "held button moves under the finger again: no click" "" \
    --touch 556,438,200,0 $FLIPPED --drag 556,438,416,368,200
expect "held art moves away: no tap and no skip" "" \
    --touch 290,360,200,0 $FLIPPED --swipe 290,360,80,360
expect "held button is removed: no click, also not once it's back" 'macro.run id="mic" on=true' \
    --touch 220,640,200,0 $EMPTY --touch 220,640,200,0 $DEFAULT --touch 220,640,200,240 \
    --tap 220,640
expect "held rail moves away: the drag ends there" "volume.set level=87" \
    --drag 80,400,80,267,0,200,0 $FLIPPED --drag 80,267,80,100,200
expect "held rail is removed: the drag ends there, also once it's back" "volume.set level=87" \
    --drag 80,400,80,267,0,200,0 $EMPTY --drag 80,267,80,200,0,0,0 $DEFAULT \
    --drag 80,200,80,100,200
expect "the same layout again changes nothing for the finger" "spotify.play_pause" \
    --touch 556,438,200,0 $DEFAULT --touch 556,438,200,240

# The UI only passes the rotation on, and stays upright itself
TURNED="--layout sim/layouts/turned.json"
got=$($SIM $DEFAULT $TURNED $DEFAULT --tap 556,438 --screenshot $SCREENS/touch.png |
    sed -nE '/^(rotation|action)/p' | paste -sd ' ' -)
[[ "$got" == "rotation: 90 action: spotify.play_pause" ]] || fail "turned: got [$got]"
echo "  ok: turned: passed on once, and touches stay the same"

# What each feature has of its own. In a subshell, so they can't get in each other's way
for tests in sim/tests/*.sh; do
    step "Simulator: $(basename "$tests" .sh)"
    (. "$tests")
done

step "Simulator: every kind of widget, two of each"
# LVGL's memory after adding and removing the widgets in the layout $1 $2 times
memory_after() {
    local rounds=() i
    for ((i = 0; i < $2; i++)); do
        rounds+=(--layout "$1" $EMPTY)
    done
    $SIM "${rounds[@]}" --wait 1000 --screenshot $SCREENS/memory.png | sed -n 's/^memory: //p'
}
# expect_no_leak "<kind>" <layout>
expect_no_leak() {
    local once often
    once=$(memory_after "$2" 1)
    often=$(memory_after "$2" 300)
    [[ -n "$once" && "$once" == "$often" ]] ||
        fail "removed $1 widgets leave something behind: $once bytes after 1 round, $often after 300"
    echo "  ok: $1: adding and removing two of them 300 times takes no memory ($often bytes)"
}
for pair in $PAIRS/*.json; do
    kind=$(basename "$pair" .json)
    # They only move, so this shows if one has something that the other doesn't. A minute starts right
    # before that, and the clock's digit is still rolling in. The music is paused, because a new
    # player moves its seek bar at other moments than the one from the default layout
    both="--scene paused --time 2026-12-14T15:34:58 --layout $pair --wait 1500"
    expect_same "$kind: two of them show the same" \
        "$both --layout $PAIRS/swapped/$kind.json --wait 32" "$both --layout $pair --wait 32"
    expect_no_leak "$kind" "$pair"
done

step "Firmware: build"
if ! command -v idf.py >/dev/null; then
    [[ -f ~/esp/esp-idf/export.sh ]] || fail "ESP-IDF not found (see README: Setup)"
    . ~/esp/esp-idf/export.sh >/dev/null 2>&1
fi
build idf.py -C firmware build
grep 'binary size' "$LOG" | sed 's/^/  /'

printf '\n\033[32mAll checks passed.\033[0m\n'
