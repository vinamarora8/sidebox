// sidebox design: the catalog page. It shows every widget in all its states (CATALOG), and has what
// happens around them: time passes, the art behind them follows the song, and it lists the actions
// the board would send to the Mac.
//
// Which states there are is up to the files in widgets/, and so is how they look and what a touch
// does.

'use strict';

const TICK_MS = 250; // how often the clock and seek bar are refreshed

const $ = (id) => document.getElementById(id);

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
  log.querySelector('.empty')?.remove();
  const line = document.createElement('li');
  line.dataset.action = action;
  line.textContent = text;
  log.append(line);
  while (log.children.length > 3) log.firstElementChild.remove();
}

/* --- Widgets -------------------------------------------------------------------------------- */

const renders = []; // shows the state of now, one per widget
const players = []; // the state of each player on the page

// `name` is what the address can end in, to see only this one
function addSection(name, { title, states }) {
  const section = document.createElement('section');
  section.id = name;
  section.innerHTML = `
    <h2><a href="#${name}">${title}</a><a class="all" href="#">Show all</a></h2>
    <div class="states"></div>`;
  for (const [caption, widgets] of Object.entries(states)) {
    const figure = document.createElement('figure');
    figure.append(...widgets.map(makePiece));
    figure.insertAdjacentHTML('beforeend', `<figcaption>${caption}</figcaption>`);
    section.lastElementChild.append(figure);
  }
  $('catalog').append(section);
}

// A widget with a piece of the screen behind it. The art there is the player's, if it is one.
function makePiece({ type, id, state }) {
  const widget = createWidget(type, { id, state, send, changed: render });
  const song = type === 'player' ? state : samplePlayer();
  if (type === 'player') players.push(state);

  const piece = document.createElement('div');
  piece.className = 'screen';
  piece.innerHTML = '<div class="backdrop" aria-hidden="true"></div>';
  const backdrop = piece.firstElementChild;
  piece.append(widget.element);
  renders.push(() => {
    widget.render();
    backdrop.style.backgroundImage = song.track === null ? '' : coverUrl(TRACKS[song.track].cover);
  });
  return piece;
}

function render() {
  for (const show of renders) show();
}

function tick() {
  for (const player of players) {
    if (!player.playing || player.track === null) continue;
    player.positionMs += TICK_MS;
    if (player.positionMs >= TRACKS[player.track].durationMs) changeTrack(player, +1);
  }
  render();
}

for (const [name, entry] of Object.entries(CATALOG)) addSection(name, entry);
render();
setInterval(tick, TICK_MS);
