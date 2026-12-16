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
C_FILES=$(git ls-files -co --exclude-standard 'ui/*.[ch]' 'ui/widgets/*.[ch]' 'firmware/main/*.[ch]' 'sim/main.c' 'sim/memory.[ch]')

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
            configurator/tests/mac.swift configurator/mac/{Editor,LayoutFile,Images,Connection}.swift &&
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
$SIM --layout sim/layouts/badges.json --screenshot sim/build/screens/badges.png >/dev/null
echo "  badges (two GitHub buttons: only unread on the left, only read on the right)"
for scene in playing inbox_full inbox_empty; do
    $SIM --scene "$scene" --layout sim/layouts/slack.json --screenshot "sim/build/screens/slack_$scene.png" >/dev/null
    echo "  slack_$scene (two Slack buttons: all workspaces on the left, one on the right)"
done
$SIM --layout sim/layouts/icons.json --screenshot sim/build/screens/icons.png >/dev/null
echo "  icons (four Slack buttons: three with the icon of their workspace, the last one see-through, and one without a workspace)"
$SIM --layout sim/layouts/icons.json --touch 220,360,200,0 --screenshot sim/build/screens/icon_pressed.png >/dev/null
echo "  icon_pressed (the icon grows along with the button)"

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
expect "few widgets: no touches for the removed ones" "" \
    $FEW --drag 80,400,80,267,200 --tap 80,640 --tap 220,640 --tap 360,640 --tap 500,640
expect "unknown widgets are skipped" 'macro.run id="lock"' \
    --layout sim/layouts/unknown.json --tap 150,115 --tap 360,80 --tap 360,640 --tap 640,80

# Several of the same kind, which are told apart by their `name`. Their actions say which one it was
COPIES="--layout sim/layouts/copies.json"
SWAPPED="--layout sim/layouts/swapped.json" # the copies of each kind trade places
EMPTY="--layout sim/layouts/empty.json"
expect "two lock buttons: both work" 'macro.run id="lock" macro.run id="lock" widget="lock-2"' \
    $COPIES --tap 220,80 --tap 80,640
expect "two microphone buttons: each knows what the other did" \
    'macro.run id="mic" on=true macro.run id="mic" on=false widget="mic-2" macro.run id="mic" on=true' \
    $COPIES --tap 80,80 --tap 640,640 --tap 80,80
expect "two GitHub buttons: both work" 'github.open github.open widget="github-2"' \
    $COPIES --tap 640,220 --tap 640,360
expect "two Slack buttons: each says which one it was" \
    'slack.open widget="slack-2" slack.open widget="slack"' $COPIES --tap 500,640 --tap 220,640
expect "Slack buttons with an icon" 'slack.open widget="slack" slack.open widget="slack-2"' \
    --layout sim/layouts/icons.json --tap 220,360 --tap 360,360
expect "drag off a Slack button cancels" "" $COPIES --swipe 220,640,220,540
expect "tap on a Slack button's badge" 'slack.open widget="slack"' $COPIES --tap 258,602
PLAYERS="--layout sim/layouts/players.json" # they need a screen of their own
PLAYERS_SWAPPED="--layout sim/layouts/players-swapped.json"
expect "two players: the buttons of both work" \
    'spotify.prev spotify.play_pause spotify.next spotify.prev widget="player-2" spotify.play_pause widget="player-2" spotify.next widget="player-2"' \
    $PLAYERS --tap 316,228 --tap 416,228 --tap 516,228 --tap 316,578 --tap 416,578 --tap 516,578
expect "two players: tap and swipe on the art of both" \
    'spotify.play_pause spotify.next spotify.play_pause widget="player-2" spotify.prev widget="player-2"' \
    $PLAYERS --tap 150,150 --swipe 250,150,100,150 --tap 150,500 --swipe 100,500,250,500
expect "two mute buttons: each knows what the other did" \
    'volume.mute muted=true widget="mute-2" volume.mute muted=false' $COPIES --tap 640,80 --tap 500,80
RAIL="--layout sim/layouts/rail.json"
RAILS="--layout sim/layouts/rails.json" # the same one, and another
RAILS_SWAPPED="--layout sim/layouts/rails-swapped.json"
expect "two rails: each goes on from where the other one left off" \
    'volume.set level=87 volume.set level=62 widget="rail-2"' \
    $RAILS --drag 80,400,80,267,0 --drag 360,400,360,533,0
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
# expect_different "<name>" "<sim args>" "<sim args>": two runs that don't
expect_different() {
    $SIM $2 --screenshot sim/build/screens/different-1.png >/dev/null
    $SIM $3 --screenshot sim/build/screens/different-2.png >/dev/null
    ! cmp -s sim/build/screens/different-1.png sim/build/screens/different-2.png ||
        fail "$1: both end on sim/build/screens/different-1.png"
    echo "  ok: $1"
}
expect_same "nothing playing: calling it off leaves the empty player" \
    "--scene idle --tap 556,438 --tap 556,438 --wait 2000" "--scene idle"
expect_same "no layout yet: still waiting for the Mac" "--scene no_layout" "--scene waiting"
expect_same "data that came before the layout" \
    "--scene no_layout $DEFAULT --wait 700" "--scene playing $DEFAULT --wait 700"
expect_same "two microphone buttons stay in step" \
    "$COPIES --tap 80,80 --wait 400" "$COPIES --tap 640,640 --wait 400"
# They only move, so this shows if one has something that the other doesn't. A minute starts right
# before it, and its digit is still rolling in
expect_same "two of the same widget show the same" \
    "--time 2026-12-14T15:34:58 $COPIES --wait 1500 $SWAPPED --wait 32" \
    "--time 2026-12-14T15:34:58 $COPIES --wait 1500 $COPIES --wait 32"
# The other way around: these two have different settings, so it shows when they trade places
BADGES="--layout sim/layouts/badges.json"
BADGES_SWAPPED="--layout sim/layouts/badges-swapped.json"
SLACKS="--layout sim/layouts/slack.json"
SLACKS_SWAPPED="--layout sim/layouts/slack-swapped.json"
expect_different "two GitHub buttons: each has its own badges" \
    "$BADGES --wait 400 $BADGES_SWAPPED --wait 400" "$BADGES --wait 400 $BADGES --wait 400"
expect_different "two Slack buttons: each has its own badge" \
    "$SLACKS --wait 400 $SLACKS_SWAPPED --wait 400" "$SLACKS --wait 400 $SLACKS --wait 400"
ICONS="--layout sim/layouts/icons.json"
ICONS_CHANGED="--layout sim/layouts/icons-changed.json" # each button has another one's workspace
# Without badges, so that only the icons can look different
expect_different "two Slack buttons: each has its own icon" \
    "--scene inbox_empty $ICONS --wait 400" "--scene inbox_empty $ICONS_CHANGED --wait 400"
# Two get another icon (one of them a see-through one), one its first, and one goes back to
# Slack's logo
expect_same "a Slack button follows its workspace" \
    "$ICONS_CHANGED --wait 400 $ICONS --wait 400" "$ICONS --wait 400 $ICONS --wait 400"
# Both the same again, while a new track is sliding in and its art fades in
expect_same "two players show the same" \
    "--scene ending $PLAYERS --wait 432 $PLAYERS_SWAPPED --wait 32" \
    "--scene ending $PLAYERS --wait 432 $PLAYERS --wait 32"
expect_same "two players stay in step" \
    "$PLAYERS --tap 416,228 --wait 2000" "$PLAYERS --tap 416,578 --wait 2000"
expect_same "two rails show the same, while the fill is easing" \
    "--scene volume_keys $RAILS --wait 432 $RAILS_SWAPPED --wait 32" \
    "--scene volume_keys $RAILS --wait 432 $RAILS --wait 32"
# Without the rail that's dragged, so that only the other one can look different
expect_same "two rails: the other one follows the finger" \
    "$RAILS --drag 360,400,360,267,200,0,0 $RAIL --wait 32" \
    "$RAILS --drag 360,400,360,267,200,0,0 $RAIL --wait 1000"
# The Mac sends the art again, to both. With the second one gone, only the first can look different
expect_same "a new player doesn't make the other one fade its art in again" \
    "--scene paused $FEW --wait 400 $PLAYERS --wait 48 $FEW --wait 32" \
    "--scene paused $FEW --wait 400 $FEW --wait 48 $FEW --wait 32"
# In between two of the updates that the Mac sends every second, so those can't be what helps. But
# long enough for the clock's digits to roll in. The music is paused, because a new player moves its
# seek bar at other moments than the old one
expect_same "widgets that are removed and added again are up to date" \
    "--scene macros_on --tap 556,438 --wait 1080 $EMPTY $DEFAULT --wait 700" \
    "--scene macros_on --tap 556,438 --wait 1080 $DEFAULT $DEFAULT --wait 700"
# A new one would still be changing color
expect_same "a button that only moves isn't built again" \
    "--scene macros_on $FLIPPED $DEFAULT --wait 32" "--scene macros_on $DEFAULT $DEFAULT --wait 32"
# After 5s without a message
expect_same "new widgets are behind the waiting screen" \
    "--scene waiting $COPIES --wait 6000" "--scene waiting"
# The volume keeps changing while they're gone. After that a finger on the rail keeps it as it is,
# so what it shows is from when it came back
expect_same "volume that comes back is up to date: rails" \
    "--scene volume_keys $RAILS $EMPTY --wait 1000 $RAILS --touch 80,300,400,0" \
    "--scene volume_keys $RAILS $RAILS --wait 1000 $RAILS --touch 80,300,400,0"
expect_same "volume that comes back is up to date: mute buttons" \
    "--scene volume_keys $COPIES --wait 48 $EMPTY --wait 1000 $COPIES --wait 1000" \
    "--scene volume_keys $COPIES --wait 48 $COPIES --wait 1000 $COPIES --wait 1000"
# The second run has both until shortly before the end
expect_same "a rail follows the Mac without a mute button" \
    "--scene volume_keys $RAIL --wait 1000 $RAIL --wait 48" \
    "--scene volume_keys $DEFAULT --wait 1000 $RAIL --wait 48"
expect_same "a mute button follows the Mac without a rail" \
    "--scene volume_keys $COPIES --wait 1000 $COPIES --wait 700" \
    "--scene volume_keys $DEFAULT --wait 1000 $COPIES --wait 700"
expect_same "held button moves away: not pressed anymore, with the finger still down" \
    "--touch 556,438,200,0 $FLIPPED --touch 556,438,400,0" "--wait 200 $FLIPPED --wait 400"
expect_same "a dropped drag doesn't leave the rail held" \
    "--scene volume_keys --drag 80,400,80,267,0,200,0 $FLIPPED --wait 1000 $DEFAULT --wait 1000" \
    "--scene volume_keys --drag 80,400,80,267,0,200,0 $DEFAULT --wait 1000 $DEFAULT --wait 1000"
expect_same "a rail that's removed during a drag doesn't leave the next one held" \
    "--scene volume_keys $RAILS --drag 80,400,80,267,0,200,0 $EMPTY --wait 1000 $RAILS --wait 1000" \
    "--scene volume_keys $RAILS --drag 80,400,80,267,0,200,0 $RAILS --wait 1000 $RAILS --wait 1000"
# While what the Mac says is still ignored
expect_same "a rail that's built right after a drag shows where it ended" \
    "$RAILS --drag 80,400,80,267,0,200,0 $EMPTY $RAILS --wait 32" \
    "$RAILS --drag 80,400,80,267,0,200,0 $EMPTY $RAILS --wait 1000"

# LVGL's memory after adding and removing every widget in the layout $1 (--layout ...) $2 times
memory_after() {
    local rounds=() i
    for ((i = 0; i < $2; i++)); do
        rounds+=($1 $EMPTY)
    done
    $SIM "${rounds[@]}" --wait 1000 --screenshot sim/build/screens/memory.png |
        sed -n 's/^memory: //p'
}
# expect_no_leak "<name>" "<layout args>"
expect_no_leak() {
    local once often
    once=$(memory_after "$2" 1)
    often=$(memory_after "$2" 300)
    [[ -n "$once" && "$once" == "$often" ]] ||
        fail "removed $1 leave something behind: $once bytes after 1 round, $often after 300"
    echo "  ok: adding and removing $1 300 times takes no memory ($often bytes)"
}
expect_no_leak "widgets" "$COPIES"
expect_no_leak "players" "$PLAYERS"
expect_no_leak "rails" "$RAILS"

step "Firmware: build"
if ! command -v idf.py >/dev/null; then
    [[ -f ~/esp/esp-idf/export.sh ]] || fail "ESP-IDF not found (see README: Setup)"
    . ~/esp/esp-idf/export.sh >/dev/null 2>&1
fi
build idf.py -C firmware build
grep 'binary size' "$LOG" | sed 's/^/  /'

printf '\n\033[32mAll checks passed.\033[0m\n'
