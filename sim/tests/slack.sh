# The Slack button: scenes, touches and copies. Run by tools/check.sh

# These two have different settings
SLACKS="--layout sim/layouts/slack.json"
SLACKS_SWAPPED="--layout sim/layouts/slack-swapped.json"
ICONS="--layout sim/layouts/icons.json"
ICONS_CHANGED="--layout sim/layouts/icons-changed.json" # each button has another one's workspace

for scene in playing inbox_full inbox_empty; do
    screenshot "slack_$scene" "two Slack buttons: all workspaces on the left, one on the right" \
        --scene "$scene" $SLACKS
done
screenshot icons "three Slack buttons: two with the icon of their workspace, one without a workspace" \
    $ICONS
screenshot icon_pressed "the icon grows along with the button" $ICONS --touch 220,360,200,0

expect "two Slack buttons: each says which one it was" \
    'slack.open widget="slack-2" slack.open widget="slack"' $SLACKS --tap 500,360 --tap 220,360
expect "Slack buttons with an icon" 'slack.open widget="slack" slack.open widget="slack-2"' \
    $ICONS --tap 220,360 --tap 360,360
expect "drag off a Slack button cancels" "" $SLACKS --swipe 220,360,220,260
expect "tap on a Slack button's badge" 'slack.open widget="slack"' $SLACKS --tap 258,322

# It shows when they trade places
expect_different "two Slack buttons: each has its own badge" \
    "$SLACKS --wait 400 $SLACKS_SWAPPED --wait 400" "$SLACKS --wait 400 $SLACKS --wait 400"
# Without badges, so that only the icons can look different
expect_different "two Slack buttons: each has its own icon" \
    "--scene inbox_empty $ICONS --wait 400" "--scene inbox_empty $ICONS_CHANGED --wait 400"
# One gets another icon, one its first, and one goes back to Slack's logo
expect_same "a Slack button follows its workspace" \
    "$ICONS_CHANGED --wait 400 $ICONS --wait 400" "$ICONS --wait 400 $ICONS --wait 400"
