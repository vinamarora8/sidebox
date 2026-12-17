// sidebox design: the catalog page. It shows one of each widget, or with a widget's name in the address
// (index.html#player) that one in all its states. And it has what happens around them: time passes,
// the art behind them follows the song, and it lists the actions the board would send to the Mac.
//
// Which states there are is up to each widget's design.js (CATALOG), and so is how they look and what a
// touch does.

'use strict';

const TICK_MS = 250; // how often the clock and seek bar are refreshed

const $ = (id) => document.getElementById(id);

/* --- Actions (board -> Mac) ----------------------------------------------------------------- */

// On the board this is ui_send_action(). The actions are the ones in widgets/*/README.md.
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

// One of each widget, in the first state that it has in CATALOG. Their names open their own view.
function showAll() {
  const shown = new Set();
  const isNew = ({ type, id }) => !shown.has(`${type} ${id}`);
  for (const [name, { title, states }] of Object.entries(CATALOG)) {
    const section = document.createElement('section');
    section.innerHTML = `<div class="pieces"></div><h2 class="name"><a href="#${name}">${title}</a></h2>`;
    for (const widgets of Object.values(states)) {
      if (!widgets.some(isNew)) continue;
      section.firstElementChild.append(makeFigure(widgets));
      for (const { type, id } of widgets) shown.add(`${type} ${id}`);
    }
    $('catalog').append(section);
  }
}

function showStates({ title, states }) {
  $('catalog').innerHTML = `<h2 class="path"><a href="#">All widgets</a> / ${title}</h2>`;
  for (const [state, widgets] of Object.entries(states)) {
    const figure = makeFigure(widgets);
    figure.insertAdjacentHTML('beforeend', `<figcaption>${state}</figcaption>`);
    $('catalog').append(figure);
  }
}

function makeFigure(widgets) {
  const figure = document.createElement('figure');
  figure.append(...widgets.map(makePiece));
  return figure;
}

// A widget with a piece of the screen behind it. The art there is the player's, if it is one.
function makePiece({ type, id, state }) {
  const widget = createWidget(type, { id, state, send, changed: render });
  const song = type === 'player' ? state : samplePlayer();
  if (type === 'player') players.push(state);

  const piece = document.createElement('div');
  piece.className = 'piece';
  piece.innerHTML = '<div class="screen" aria-hidden="true"><div class="backdrop"></div></div>';
  const backdrop = piece.querySelector('.backdrop');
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

const name = location.hash.slice(1);
if (Object.hasOwn(CATALOG, name)) showStates(CATALOG[name]);
else showAll();
addEventListener('hashchange', () => location.reload()); // also puts back what was touched
render();
setInterval(tick, TICK_MS);
