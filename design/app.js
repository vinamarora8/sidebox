// sidebox design: the catalog page. It shows one of each widget, or with a widget's name in the address
// (index.html#player) that one in all its states. index.html#pages is a whole screen, with pages to swipe
// between. And it has what happens around them: time passes,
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

function makeWidget({ type, id, y, state }) {
  const widget = createWidget(type, { id, y, state, send, changed: render });
  if (type === 'player') players.push(state);
  renders.push(widget.render);
  return widget.element;
}

// The art of a song, blurred
function makeBackdrop(song) {
  const backdrop = document.createElement('div');
  backdrop.className = 'backdrop';
  renders.push(() => {
    backdrop.style.backgroundImage = song.track === null ? '' : coverUrl(TRACKS[song.track].cover);
  });
  return backdrop;
}

// A widget with a piece of the screen behind it, as tall as its panel if that's open. The art there is the
// player's, if it is one.
function makePiece(widget) {
  const piece = document.createElement('div');
  piece.className = 'piece';
  piece.style.setProperty('--room-above', `${widget.above ?? 0}px`);
  piece.style.setProperty('--room-below', `${widget.below ?? 0}px`);
  piece.innerHTML = '<div class="screen" aria-hidden="true"></div>';
  piece.firstElementChild.append(makeBackdrop(widget.type === 'player' ? widget.state : samplePlayer()));
  piece.append(makeWidget(widget));
  return piece;
}

/* --- Pages ---------------------------------------------------------------------------------- */

// Each has a few widgets: [x, y, type, id]
const SAMPLE_PAGES = [
  [[24, 24, 'rail'], [164, 24, 'player'], [164, 374, 'claude'], [444, 374, 'clock'], [24, 584, 'mute'], [164, 584, 'macro', 'mic'], [304, 584, 'macro', 'awake'], [444, 584, 'github'], [584, 584, 'slack']],
  [[24, 24, 'clock'], [304, 24, 'claude'], [584, 24, 'macro', 'lock'], [584, 164, 'macro', 'screenshot'], [24, 234, 'github'], [164, 234, 'volume']],
  [[94, 199, 'player']],
];

function showPages() {
  $('catalog').innerHTML = '<h2 class="path"><a href="#">All widgets</a> / Pages</h2>';
  const song = samplePlayer(), volume = sampleVolume(); // the players and the volume widgets share theirs
  const stateOf = { player: song, rail: volume, mute: volume, volume };
  $('catalog').append(createPages(SAMPLE_PAGES.map((widgets) => {
    const page = document.createElement('div');
    page.className = 'screen';
    page.append(makeBackdrop(song), ...widgets.map(([x, y, type, id]) => {
      const element = makeWidget({ type, id, y, state: stateOf[type] });
      Object.assign(element.style, { position: 'absolute', left: `${x}px`, top: `${y}px` });
      return element;
    }));
    return page;
  })));
  players.splice(1); // or the song would go on once per player
}

// For the first page: only the dots, since the widgets are all there already
function showPagesLink() {
  const section = document.createElement('section');
  section.innerHTML = '<div class="piece empty"><div class="screen"></div><div class="dots"></div></div><h2 class="name"><a href="#pages">Pages</a></h2>';
  section.firstElementChild.firstElementChild.append(makeBackdrop(samplePlayer()));
  showDots(section.querySelector('.dots'), SAMPLE_PAGES.length, 0);
  $('catalog').append(section);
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
if (Object.hasOwn(CATALOG, name)) {
  showStates(CATALOG[name]);
} else if (name === 'pages') {
  showPages();
} else {
  showAll();
  showPagesLink();
}
addEventListener('hashchange', () => location.reload()); // also puts back what was touched
render();
setInterval(tick, TICK_MS);
