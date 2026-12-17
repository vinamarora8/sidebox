# The player: scenes, touches and copies. Run by tools/check.sh

for scene in paused long idle no_access; do
    screenshot "$scene" "" --scene "$scene"
done
screenshot pressed "play/pause held down" --touch 556,438,200,0
screenshot pausing "the play icon is popping in, the art is dimming" --touch 556,438,80,80
screenshot next "the new track is coming in from the right" --touch 656,438,80,64
screenshot prev "the new track is coming in from the left" --tap 656,438 --touch 456,438,80,64
screenshot opening "nothing playing, and play was tapped: the Mac is opening Spotify" \
    --scene idle --tap 556,438
screenshot ending "the track ended on its own: like next, but no button moves" \
    --scene ending --wait 364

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
expect "drag off the art, not sideways" "" --swipe 290,360,290,560
expect "tap on the art's edge while the title slides in over it" \
    "spotify.next spotify.prev spotify.play_pause" \
    --tap 656,438 --touch 456,438,80,32 --touch 412,300,16,240
expect "tap on title does nothing" "" --tap 500,250
expect "nothing playing: play button" "spotify.play_pause" --scene idle --tap 556,438
expect "nothing playing: tap on the empty art" "spotify.play_pause" --scene idle --tap 290,360
expect "nothing playing: a second tap calls it off" "spotify.play_pause spotify.play_pause" \
    --scene idle --tap 556,438 --tap 556,438 --wait 2000
expect_same "nothing playing: calling it off leaves the empty player" \
    "--scene idle --tap 556,438 --tap 556,438 --wait 2000" "--scene idle"
expect "nothing playing: no skipping" "" \
    --scene idle --tap 456,438 --tap 656,438 --swipe 400,360,180,360
expect "nothing playing: skipping works once Spotify plays" "spotify.play_pause spotify.next" \
    --scene idle --tap 556,438 --wait 1500 --tap 656,438
expect "no access to Spotify: no controls" "" \
    --scene no_access --tap 556,438 --tap 290,360 --tap 656,438 --swipe 400,360,180,360

expect "flipped: playback buttons" "spotify.prev spotify.play_pause spotify.next" \
    $FLIPPED --tap 316,368 --tap 416,368 --tap 516,368
expect "flipped: tap and swipe on art" "spotify.play_pause spotify.next" \
    $FLIPPED --tap 150,290 --swipe 260,290,40,290

PLAYERS="--layout $PAIRS/player.json"
PLAYERS_SWAPPED="--layout $PAIRS/swapped/player.json"
expect "two players: the buttons of both work" \
    'spotify.prev spotify.play_pause spotify.next spotify.prev widget="player-2" spotify.play_pause widget="player-2" spotify.next widget="player-2"' \
    $PLAYERS --tap 316,228 --tap 416,228 --tap 516,228 --tap 456,578 --tap 556,578 --tap 656,578
expect "two players: tap and swipe on the art of both" \
    'spotify.play_pause spotify.next spotify.play_pause widget="player-2" spotify.prev widget="player-2"' \
    $PLAYERS --tap 150,150 --swipe 250,150,100,150 --tap 290,500 --swipe 240,500,390,500
# While a new track is sliding in and its art fades in
expect_same "two players show the same" \
    "--scene ending $PLAYERS --wait 432 $PLAYERS_SWAPPED --wait 32" \
    "--scene ending $PLAYERS --wait 432 $PLAYERS --wait 32"
expect_same "two players stay in step" \
    "$PLAYERS --tap 416,228 --wait 2000" "$PLAYERS --tap 556,578 --wait 2000"
# The Mac sends the art again, to both. With the second one gone, only the first can look different
expect_same "a new player doesn't make the other one fade its art in again" \
    "--scene paused $FEW --wait 400 $PLAYERS --wait 48 $FEW --wait 32" \
    "--scene paused $FEW --wait 400 $FEW --wait 48 $FEW --wait 32"
