#!/usr/bin/env bash
# Run before every commit (and before opening a PR). Everything must pass.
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
C_FILES=$(git ls-files -co --exclude-standard 'ui/*.[ch]' 'ui/widgets/*.[ch]' 'firmware/main/*.[ch]' 'sim/main.c')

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
        xcrun swiftc -swift-version 6 -target "$(uname -m)-apple-macosx14.0" -o "$MAC_DIR/test" \
            configurator/tests/mac.swift configurator/mac/{Editor,LayoutFile,Connection}.swift &&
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

step "Simulator: scenes -> sim/build/screens/"
mkdir -p sim/build/screens
for scene in playing paused long idle no_access waiting fonts muted no_volume macros_on inbox_full inbox_empty; do
    $SIM --scene "$scene" --screenshot "sim/build/screens/$scene.png" >/dev/null
    echo "  $scene"
done
$SIM --touch 556,438,200,0 --screenshot sim/build/screens/pressed.png >/dev/null
echo "  pressed (play/pause held down)"
$SIM --touch 640,640,200,0 --screenshot sim/build/screens/github_pressed.png >/dev/null
echo "  github_pressed (the badges grow along with the button)"
$SIM --time 2026-12-14T15:34:59 --wait 550 --screenshot sim/build/screens/minute.png >/dev/null
echo "  minute (3:34 -> 3:35, only the last digit is rolling in)"
$SIM --time 2026-12-14T09:59:59 --wait 550 --screenshot sim/build/screens/hour.png >/dev/null
echo "  hour (9:59 -> 10:00, every digit is rolling in)"
$SIM --drag 80,400,80,267,200,400,0 --screenshot sim/build/screens/dragging.png >/dev/null
echo "  dragging (volume rail held, up by a quarter)"
$SIM --touch 556,438,80,80 --screenshot sim/build/screens/pausing.png >/dev/null
echo "  pausing (the play icon is popping in, the art is dimming)"
$SIM --touch 656,438,80,64 --screenshot sim/build/screens/next.png >/dev/null
echo "  next (the new track is coming in from the right)"
$SIM --tap 656,438 --touch 456,438,80,64 --screenshot sim/build/screens/prev.png >/dev/null
echo "  prev (the new track is coming in from the left)"
$SIM --scene idle --tap 556,438 --screenshot sim/build/screens/opening.png >/dev/null
echo "  opening (nothing playing, and play was tapped: the Mac is opening Spotify)"
$SIM --scene ending --wait 364 --screenshot sim/build/screens/ending.png >/dev/null
echo "  ending (the track ended on its own: like next, but no button moves)"
$SIM --layout sim/layouts/flipped.json --screenshot sim/build/screens/flipped.png >/dev/null
echo "  flipped (every widget somewhere else: the default layout, turned by 180 degrees)"
BUTTON="--layout sim/layouts/volume.json"         # the volume button in the bottom left corner
BUTTON_TOP="--layout sim/layouts/volume_top.json" # in the top left one
$SIM $BUTTON --wait 300 --screenshot sim/build/screens/volume.png >/dev/null
echo "  volume (the volume button, with its ring)"
$SIM $BUTTON --touch 80,640,432,0 --screenshot sim/build/screens/volume_opening.png >/dev/null
echo "  volume_opening (stretching into a slider, over the rail)"
$SIM $BUTTON --touch 80,640,400,600 --screenshot sim/build/screens/volume_open.png >/dev/null
echo "  volume_open"
$SIM $BUTTON --scene muted --touch 80,640,400,600 --screenshot sim/build/screens/volume_open_muted.png >/dev/null
echo "  volume_open_muted"
$SIM $BUTTON_TOP --touch 80,80,400,600 --screenshot sim/build/screens/volume_open_down.png >/dev/null
echo "  volume_open_down (over the art)"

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
expect "play/pause button" "spotify.play_pause" --tap 556,438
expect "edge of a button" "spotify.play_pause" --touch 601,438,200,240
expect "second tap while the button springs back" "spotify.play_pause spotify.play_pause" \
    --touch 556,438,48,48 --touch 556,438,48,240
expect "prev + next buttons" "spotify.prev spotify.next" --tap 456,438 --tap 656,438
expect "next again, right away" "spotify.next spotify.next" \
    --touch 656,438,48,48 --touch 656,438,48,240
expect "tap on art" "spotify.play_pause" --tap 290,360
expect "swipe art left" "spotify.next" --swipe 400,360,180,360
expect "swipe art right" "spotify.prev" --swipe 180,360,400,360
expect "small wobble on art is a tap" "spotify.play_pause" --swipe 290,360,319,364
expect "short drag on art is a skip" "spotify.next" --swipe 290,360,259,364
expect "swipe that ends off the art" "spotify.next" --swipe 180,360,20,360
expect "drag off a button cancels" "" --swipe 556,438,556,330
expect "drag off a button and back" "spotify.play_pause" \
    --drag 556,438,556,330,200,0,0 --drag 556,330,556,438,200
expect "small wobble off a button's edge is a tap" "spotify.play_pause" --swipe 556,483,556,498
expect "drag from one button to the next" "" --swipe 556,438,656,438
expect "drag from a button onto the art" "" --swipe 556,438,290,360
expect "drag from mute onto the volume rail" "" --swipe 80,640,80,400
expect "drag off the art, not sideways" "" --swipe 290,360,290,560
expect "tap on the art's edge while the title slides in over it" \
    "spotify.next spotify.prev spotify.play_pause" \
    --tap 656,438 --touch 456,438,80,32 --touch 412,300,16,240
expect "tap on title does nothing" "" --tap 500,250
expect "nothing playing: play button" "spotify.play_pause" --scene idle --tap 556,438
expect "nothing playing: tap on the empty art" "spotify.play_pause" --scene idle --tap 290,360
expect "nothing playing: a second tap calls it off" "spotify.play_pause spotify.play_pause" \
    --scene idle --tap 556,438 --tap 556,438 --wait 2000
expect "nothing playing: no skipping" "" \
    --scene idle --tap 456,438 --tap 656,438 --swipe 400,360,180,360
expect "nothing playing: skipping works once Spotify plays" "spotify.play_pause spotify.next" \
    --scene idle --tap 556,438 --wait 1500 --tap 656,438
expect "no access to Spotify: no controls" "" \
    --scene no_access --tap 556,438 --tap 290,360 --tap 656,438 --swipe 400,360,180,360
expect "helper not running: no controls" "" --scene waiting --tap 556,438 --tap 220,640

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

# The volume button: its slider is 392px tall, and a drag starts after 8px. Where the slider goes there
# is the rail, or the art: a tap there tells whether it's open
expect "volume button: tap, and again right away" "volume.mute muted=true volume.mute muted=false" \
    $BUTTON --touch 80,640,48,48 --touch 80,640,48,240
expect "volume button: small wobble is a tap" "volume.mute muted=true" $BUTTON --swipe 80,640,86,647
expect "volume button: drag up a quarter" "volume.set level=87" $BUTTON --drag 80,640,80,534,0
expect "volume button: drag off sideways cancels" "" $BUTTON --drag 80,640,180,640,100,500
expect "volume button: muted, moving the level unmutes" "volume.set level=87 volume.mute muted=true" \
    $BUTTON --scene muted --drag 80,640,80,534,0 --tap 80,640
expect "volume button: holding still opens it, and doesn't mute" "volume.mute muted=true" \
    $BUTTON --touch 80,640,400,240 --tap 80,400
expect "volume button: drag the open slider by its other end" "volume.set level=12" \
    $BUTTON --touch 80,640,400,300 --drag 80,350,80,554,0
expect "volume button: closes after a while" "" $BUTTON --touch 80,640,400,2800 --tap 80,400
expect "volume button: closes soon after a drag in one go" "volume.set level=87" \
    $BUTTON --drag 80,640,80,534,0,0,1000 --tap 80,400
expect "volume button: a drag that runs out of screen leaves it open" \
    "volume.set level=44 volume.mute muted=true" $BUTTON --drag 80,640,80,719,0,0,1000 --tap 80,400
expect "volume button: touching something else only closes it" "spotify.play_pause" \
    $BUTTON --touch 80,640,400,240 --tap 556,438 --tap 556,438
expect "volume button: swiping something else only closes it" "" \
    $BUTTON --touch 80,640,400,240 --swipe 400,360,180,360
expect "volume button: near the top it opens downwards, and up is still louder" \
    "volume.mute muted=true volume.set level=87" \
    $BUTTON_TOP --touch 80,80,400,240 --tap 80,380 --drag 80,380,80,274,0
expect "volume button: drag down near the top" "volume.set level=37" $BUTTON_TOP --drag 80,80,80,186,0
expect "volume button: no volume control" "" \
    $BUTTON --scene no_volume --tap 80,640 --drag 80,640,80,534,200 --touch 80,640,400,240 --tap 80,400
expect "volume button: helper not running" "" $BUTTON --scene waiting --tap 80,640
expect_slow_drag "volume button: slow drag is throttled" 10 \
    $BUTTON --drag 80,640,80,600,0 --drag 80,350,80,593,1000

# Macros
expect "microphone: on and off again" \
    'macro.run id="mic" on=true macro.run id="mic" on=false' --tap 220,640 --tap 220,640
expect "microphone again, right away" 'macro.run id="mic" on=true macro.run id="mic" on=false' \
    --touch 220,640,48,48 --touch 220,640,48,240
expect "microphone and keep awake, already on" \
    'macro.run id="mic" on=false macro.run id="awake" on=false' \
    --scene macros_on --tap 220,640 --tap 360,640
expect "screenshot" 'macro.run id="screenshot"' --tap 500,640
expect "no microphone: its button does nothing" 'macro.run id="awake" on=true' \
    --scene no_mic --tap 220,640 --tap 360,640
expect "macros work with nothing playing" 'macro.run id="screenshot"' --scene idle --tap 500,640
expect "drag from one macro to the next" "" --swipe 360,640,500,640

# GitHub
expect "GitHub button" "github.open" --tap 640,640
expect "tap on a badge" "github.open github.open" --tap 678,602 --tap 678,678
expect "GitHub button with no badges" "github.open" --scene inbox_empty --tap 640,640
expect "drag off the GitHub button cancels" "" --swipe 640,640,640,540

# Layouts. What the widgets do may not depend on where they are
DEFAULT="--layout host/sidebox_host/default_layout.json"
FLIPPED="--layout sim/layouts/flipped.json"
expect "flipped: playback buttons" "spotify.prev spotify.play_pause spotify.next" \
    $FLIPPED --tap 316,368 --tap 416,368 --tap 516,368
expect "flipped: tap and swipe on art" "spotify.play_pause spotify.next" \
    $FLIPPED --tap 150,290 --swipe 260,290,40,290
expect "flipped: volume" "volume.set level=87 volume.mute muted=true" \
    $FLIPPED --drag 640,500,640,367,0 --tap 640,80
expect "flipped: macros" \
    'macro.run id="mic" on=true macro.run id="awake" on=true macro.run id="screenshot"' \
    $FLIPPED --tap 500,80 --tap 360,80 --tap 220,80
expect "flipped: GitHub" "github.open" $FLIPPED --tap 80,80
expect "flipped and back" "spotify.play_pause" \
    $FLIPPED --wait 100 $DEFAULT --tap 556,438

# Only the player and the lock button, both somewhere else
FEW="--layout sim/layouts/few.json"
expect "few widgets: they work" 'spotify.play_pause macro.run id="lock"' \
    $FEW --tap 486,228 --tap 360,570
expect "few widgets: nothing where the others used to be" "" \
    $FEW --tap 556,438 --tap 290,420 --tap 640,640
expect "few widgets: no touches for the hidden ones" "" \
    $FEW --drag 80,400,80,267,200 --tap 80,640 --tap 220,640 --tap 360,640 --tap 500,640
expect "unknown widgets are skipped" 'macro.run id="lock"' \
    --layout sim/layouts/unknown.json --tap 150,115 --tap 360,80 --tap 360,640 --tap 640,80
expect "no layout yet: no controls" "" --scene no_layout --tap 556,438 --tap 220,640

# The layout changes while a finger is down (it never lifts in between: UP_MS is 0)
expect "held button moves away: no click" "spotify.play_pause" \
    --touch 556,438,200,0 $FLIPPED --touch 556,438,200,240 --tap 416,368
expect "held button becomes another widget: no touch for that one" "" \
    --touch 640,640,200,0 $FLIPPED --drag 640,640,640,500,200
expect "held button moves under the finger again: no click" "" \
    --touch 556,438,200,0 $FLIPPED --drag 556,438,416,368,200
expect "held art moves away: no tap and no skip" "" \
    --touch 290,360,200,0 $FLIPPED --swipe 290,360,80,360
expect "held rail moves away: the drag ends there" "volume.set level=87" \
    --drag 80,400,80,267,0,200,0 $FLIPPED --drag 80,267,80,100,200
expect "dragged volume button moves away: the drag ends there" "volume.set level=87" \
    $BUTTON --drag 80,640,80,534,0,200,0 $BUTTON_TOP --drag 80,534,80,300,200
expect "held volume button moves away: it doesn't open, or mute" "" \
    $BUTTON --touch 80,640,200,0 $BUTTON_TOP --touch 80,640,400,240
expect "open slider moves away: it closes, and touches go to the others" "spotify.play_pause" \
    $BUTTON --touch 80,640,400,240 $BUTTON_TOP --tap 416,438
expect "open slider is taken off the screen" "spotify.play_pause" \
    $BUTTON --touch 80,640,400,240 $DEFAULT --tap 556,438
expect "the same layout again changes nothing for the finger" "spotify.play_pause" \
    --touch 556,438,200,0 $DEFAULT --touch 556,438,200,240

# The UI only passes the rotation on, and stays upright itself
TURNED="--layout sim/layouts/turned.json"
got=$($SIM $DEFAULT $TURNED $DEFAULT --tap 556,438 --screenshot sim/build/screens/touch.png |
    sed -nE '/^(rotation|action)/p' | paste -sd ' ' -)
[[ "$got" == "rotation: 90 action: spotify.play_pause" ]] || fail "turned: got [$got]"
echo "  ok: turned: passed on once, and touches stay the same"

# expect_same "<name>" "<sim args>" "<sim args>": two runs that end on the same screen
expect_same() {
    $SIM $2 --screenshot sim/build/screens/same-1.png >/dev/null
    $SIM $3 --screenshot sim/build/screens/same-2.png >/dev/null
    cmp -s sim/build/screens/same-1.png sim/build/screens/same-2.png ||
        fail "$1: see sim/build/screens/same-1.png and same-2.png"
    echo "  ok: $1"
}
expect_same "nothing playing: calling it off leaves the empty player" \
    "--scene idle --tap 556,438 --tap 556,438 --wait 2000" "--scene idle"
EMPTY="--layout sim/layouts/empty.json"
expect_same "no layout yet: still waiting for the Mac" "--scene no_layout" "--scene waiting"
expect_same "data that came before the layout" \
    "--scene no_layout $DEFAULT --wait 100" "--scene playing $DEFAULT --wait 100"
# They come back 2.7s in: right before the Mac resends everything, so that can't be what helps
expect_same "hidden widgets follow along: new track and minute" \
    "--scene ending --time 2026-12-14T15:34:58 $EMPTY --wait 2000 $DEFAULT --wait 100" \
    "--scene ending --time 2026-12-14T15:34:58 $DEFAULT --wait 2000 $DEFAULT --wait 100"
expect_same "hidden widgets follow along: volume" \
    "--scene volume_keys $EMPTY --wait 2000 $DEFAULT --wait 48" \
    "--scene volume_keys $DEFAULT --wait 2000 $DEFAULT --wait 48"
expect_same "held button moves away: not pressed anymore, with the finger still down" \
    "--touch 556,438,200,0 $FLIPPED --touch 556,438,400,0" "--wait 200 $FLIPPED --wait 400"
expect_same "a closed slider leaves nothing behind" \
    "$BUTTON --touch 80,640,400,240 --tap 556,600 --wait 1000" "$BUTTON --wait 1960"
expect_same "the volume widgets stay in step" \
    "$BUTTON --drag 80,640,80,534,0 --wait 2000" "$BUTTON --drag 80,400,80,267,0 --wait 2000"
expect_same "a dropped drag doesn't leave the rail held" \
    "--scene volume_keys --drag 80,400,80,267,0,200,0 $FLIPPED --wait 1000 $DEFAULT --wait 1000" \
    "--scene volume_keys --drag 80,400,80,267,0,200,0 $DEFAULT --wait 1000 $DEFAULT --wait 1000"

step "Firmware: build"
if ! command -v idf.py >/dev/null; then
    [[ -f ~/esp/esp-idf/export.sh ]] || fail "ESP-IDF not found (see README: Setup)"
    . ~/esp/esp-idf/export.sh >/dev/null 2>&1
fi
build idf.py -C firmware build
grep 'binary size' "$LOG" | sed 's/^/  /'

printf '\n\033[32mAll checks passed.\033[0m\n'
