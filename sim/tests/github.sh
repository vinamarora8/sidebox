# The GitHub button: scenes, touches and copies. Run by tools/check.sh

# These two have different settings
BADGES="--layout sim/layouts/badges.json"
BADGES_SWAPPED="--layout sim/layouts/badges-swapped.json"

screenshot inbox_full "" --scene inbox_full
screenshot inbox_empty "" --scene inbox_empty
screenshot github_pressed "the badges grow along with the button" --touch 640,640,200,0
screenshot badges "two GitHub buttons: only unread on the left, only read on the right" $BADGES

expect "GitHub button" "github.open" --tap 640,640
expect "tap on a badge" "github.open github.open" --tap 678,602 --tap 678,678
expect "GitHub button with no badges" "github.open" --scene inbox_empty --tap 640,640
expect "drag off the GitHub button cancels" "" --swipe 640,640,640,540
expect "flipped: GitHub" "github.open" $FLIPPED --tap 80,80

expect "two GitHub buttons: both work" 'github.open github.open widget="github-2"' \
    $BADGES --tap 220,360 --tap 500,360
# It shows when they trade places
expect_different "two GitHub buttons: each has its own badges" \
    "$BADGES --wait 400 $BADGES_SWAPPED --wait 400" "$BADGES --wait 400 $BADGES --wait 400"
