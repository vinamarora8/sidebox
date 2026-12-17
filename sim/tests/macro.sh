# The macro buttons: scenes, touches and copies. Run by tools/check.sh

screenshot macros_on "" --scene macros_on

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
expect "flipped: macros" \
    'macro.run id="mic" on=true macro.run id="awake" on=true macro.run id="screenshot"' \
    $FLIPPED --tap 500,80 --tap 360,80 --tap 220,80

LOCKS="--layout $PAIRS/macro-lock.json"
MICS="--layout $PAIRS/macro-mic.json"
expect "two lock buttons: both work" 'macro.run id="lock" macro.run id="lock" widget="lock-2"' \
    $LOCKS --tap 80,80 --tap 640,640
expect "two microphone buttons: each knows what the other did" \
    'macro.run id="mic" on=true macro.run id="mic" on=false widget="mic-2" macro.run id="mic" on=true' \
    $MICS --tap 80,80 --tap 640,640 --tap 80,80
expect_same "two microphone buttons stay in step" \
    "$MICS --tap 80,80 --wait 400" "$MICS --tap 640,640 --wait 400"
