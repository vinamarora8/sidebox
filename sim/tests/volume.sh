# The volume rail and the mute button: scenes, touches and copies. Run by tools/check.sh
#
# The rail is 532px tall, and the fake Mac starts at 62

screenshot muted "" --scene muted
screenshot no_volume "" --scene no_volume
screenshot dragging "volume rail held, up by a quarter" --drag 80,400,80,267,200,400,0

expect "tap on the rail does nothing" "" --tap 80,300
expect "drag up a quarter of the rail" "volume.set level=87" --drag 80,400,80,267,0
expect "drag down a quarter, left of the rail" "volume.set level=37" --drag 8,267,8,400,0
expect "drag past the top" "volume.set level=100" --drag 80,560,80,10,0
expect "drag from mute onto the volume rail" "" --swipe 80,640,80,400
expect "mute button" "volume.mute muted=true" --tap 80,640
expect "mute button again, right away" "volume.mute muted=true volume.mute muted=false" \
    --touch 80,640,48,48 --touch 80,640,48,240
expect "muted: tap on the rail does nothing" "volume.mute muted=false" \
    --scene muted --tap 80,300 --tap 80,640
expect "muted: moving the level unmutes" "volume.set level=87 volume.mute muted=true" \
    --scene muted --drag 80,400,80,267,0 --tap 80,640
expect "no volume control: no volume controls" "" \
    --scene no_volume --drag 80,400,80,267,200 --tap 80,640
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
expect "flipped: volume" "volume.set level=87 volume.mute muted=true" \
    $FLIPPED --drag 640,500,640,367,0 --tap 640,80

MUTES="--layout $PAIRS/mute.json"
RAIL="--layout sim/layouts/rail.json"
RAILS="--layout $PAIRS/rail.json" # the same one, and another
RAILS_SWAPPED="--layout $PAIRS/swapped/rail.json"
expect "two mute buttons: each knows what the other did" \
    'volume.mute muted=true widget="mute-2" volume.mute muted=false' $MUTES --tap 640,640 --tap 80,80
expect "two rails: each goes on from where the other one left off" \
    'volume.set level=87 volume.set level=62 widget="rail-2"' \
    $RAILS --drag 80,400,80,267,0 --drag 640,400,640,533,0
expect_same "two rails show the same, while the fill is easing" \
    "--scene volume_keys $RAILS --wait 432 $RAILS_SWAPPED --wait 32" \
    "--scene volume_keys $RAILS --wait 432 $RAILS --wait 32"
# Without the rail that's dragged, so that only the other one can look different
expect_same "two rails: the other one follows the finger" \
    "$RAILS --drag 640,400,640,267,200,0,0 $RAIL --wait 32" \
    "$RAILS --drag 640,400,640,267,200,0,0 $RAIL --wait 1000"

# The volume keeps changing while they're gone. After that a finger on the rail keeps it as it is,
# so what it shows is from when it came back
expect_same "volume that comes back is up to date: rails" \
    "--scene volume_keys $RAILS $EMPTY --wait 1000 $RAILS --touch 80,300,400,0" \
    "--scene volume_keys $RAILS $RAILS --wait 1000 $RAILS --touch 80,300,400,0"
expect_same "volume that comes back is up to date: mute buttons" \
    "--scene volume_keys $MUTES --wait 48 $EMPTY --wait 1000 $MUTES --wait 1000" \
    "--scene volume_keys $MUTES --wait 48 $MUTES --wait 1000 $MUTES --wait 1000"
# The second run has both until shortly before the end
expect_same "a rail follows the Mac without a mute button" \
    "--scene volume_keys $RAIL --wait 1000 $RAIL --wait 48" \
    "--scene volume_keys $DEFAULT --wait 1000 $RAIL --wait 48"
expect_same "a mute button follows the Mac without a rail" \
    "--scene volume_keys $MUTES --wait 1000 $MUTES --wait 700" \
    "--scene volume_keys $DEFAULT --wait 1000 $MUTES --wait 700"

# The layout changes during a drag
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
