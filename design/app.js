// sidebox screen design: the page. Where each widget goes, and what happens around them: time
// passes, and it lists the actions the board would send to the Mac.
//
// How the widgets look and what a touch does is in theme.* and widgets/.

'use strict';

// Where each widget goes: its top left corner, in board pixels. Its size is in its stylesheet.
//
//   x:  24 .. 136 | 164 .............. 416 | 444 .............. 696           (720 wide)
//       rail        clock                    claude                           y  24..206
//       (y 24..556) player                                                    y 234..556
//
//   x:  24 .. 136 | 164 .. 276 | 304 .. 416 | 444 .. 556 | 584 .. 696
//       mute        macro        macro        macro        github             y 584..696
const LAYOUT = [
  { type: 'rail', x: 24, y: 24 },
  { type: 'mute', x: 24, y: 584 },
  { type: 'clock', x: 164, y: 24 },
  { type: 'claude', x: 444, y: 24 },
  { type: 'player', x: 164, y: 234 },
  { type: 'macro', id: 'mic', x: 164, y: 584 },
  { type: 'macro', id: 'awake', x: 304, y: 584 },
  { type: 'macro', id: 'screenshot', x: 444, y: 584 },
  { type: 'github', x: 584, y: 584 },
];

const TICK_MS = 250; // how often the clock and seek bar are refreshed

// What the address can end in, to see the screen when there is no song to show
const STATES = {
  '#idle': { playing: false, track: null }, // Spotify is closed
  '#no-access': { playing: false, track: null, denied: true }, // macOS keeps the helper out of it
};

const $ = (id) => document.getElementById(id);
const screen = $('screen');

/* --- Actions (board -> Mac) ----------------------------------------------------------------- */

// On the board this is ui_send_action(). The actions are the ones in docs/protocol.md.
function send(action, params) {
  const text = params ? `${action} ${JSON.stringify(params)}` : action;
  const log = $('log');
  const last = log.lastElementChild;
  if (action === 'volume.set' && last?.dataset.action === action) {
    last.textContent = text; // a drag sends many of these: show the latest, not a wall of them
    return;
  }
  log.querySelector('.log-empty')?.remove();
  const line = document.createElement('li');
  line.dataset.action = action;
  line.textContent = text;
  log.append(line);
  while (log.children.length > 3) log.firstElementChild.remove();
}

/* --- Widgets -------------------------------------------------------------------------------- */

const volume = sampleVolume(); // one for both volume widgets, so they stay in step
const player = { ...samplePlayer(), ...STATES[location.hash] }; // the backdrop follows it too
const states = { rail: volume, mute: volume, player }; // the others have their own

const widgets = LAYOUT.map(({ type, id, x, y }) => {
  const widget = createWidget(type, { id, state: states[type], send, changed: render });
  widget.element.style.left = `${x}px`;
  widget.element.style.top = `${y}px`;
  screen.append(widget.element);
  return widget;
});

function render() {
  for (const widget of widgets) widget.render();
  $('backdrop').style.backgroundImage = player.track === null ? '' : coverUrl(TRACKS[player.track].cover);
}

function tick() {
  if (player.playing && player.track !== null) {
    player.positionMs += TICK_MS;
    if (player.positionMs >= TRACKS[player.track].durationMs) changeTrack(player, +1);
  }
  render();
}

/* --- Window --------------------------------------------------------------------------------- */

// The screen is 720 board pixels; shrink it (never enlarge) to fit a small window
function fit() {
  const scale = Math.min(1, (innerWidth - 32) / 720, (innerHeight - 150) / 720);
  screen.style.transform = `scale(${scale})`;
  $('fit').style.width = $('fit').style.height = `${720 * scale}px`;
}

addEventListener('resize', fit);
addEventListener('hashchange', () => location.reload());
fit();
render();
setInterval(tick, TICK_MS);
