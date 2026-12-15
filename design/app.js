// sidebox screen design: behavior.
//
// Plain DOM, no build step: open index.html. All state is in `state`; a handler changes it
// and calls render(). Look, layout and motion live in style.css. This file decides what is
// shown and when, and says which action the board would send to the Mac for each touch.

'use strict';

// Sample data, standing in for what the Mac sends. `cover` draws a stand-in for album art.
const TRACKS = [
  { title: 'Low Tide', artist: 'Marlowe Park', durationMs: 221000,
    cover: { bg: '#27477a', sun: [152, 136, 74, '#f4a259'], band: [196, '#132a4d'], dot: [245, 49, 9, '#f6e7c8'] } },
  { title: 'Paper Lanterns', artist: 'The Night Shift', durationMs: 187000,
    cover: { bg: '#8c2433', sun: [104, 112, 68, '#f7c650'], band: [304, '#8c2433'], dot: [210, 202, 52, '#ef7f45'] } },
  { title: 'Slow Motion Summer', artist: 'Ines Calder', durationMs: 254000,
    cover: { bg: '#2f7a59', sun: [250, 54, 100, '#f6b9c6'], band: [228, '#1d4d38'], dot: [70, 172, 22, '#ffe27a'] } },
];
const USAGE_LEFT = { session: 58, weekly: 39, fable: 72 }; // percent of each Claude limit left
// Percent of each limit's window left: what would be left if usage were spread evenly. A fill that
// ends before the pace bar means that at this rate the limit runs out before it resets.
const PACE = { session: 40, weekly: 52, fable: 52 };

const TICK_MS = 250;         // how often the clock and seek bar are refreshed
const RESTART_AFTER_MS = 3000; // "previous" restarts the track once it is this far in
const SWIPE_PX = 30;         // a sideways drag on the art longer than this is a skip, not a tap
const SLOP_PX = 20;          // a finger this far outside a button still counts as on it

const state = { playing: true, track: 0, positionMs: 84000, volume: 62, muted: false, dragging: false };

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

/* --- Small helpers -------------------------------------------------------------------------- */

const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
const clock = (ms) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, '0')}`;

// Restart a one-shot CSS animation (style.css, "Motion") on an element
function replay(element, name) {
  element.classList.remove('in-next', 'in-prev', 'fade-in', 'nudge-next', 'nudge-prev', 'roll');
  void element.offsetWidth; // makes the browser notice the class went away
  element.classList.add(name);
}

function coverUrl({ bg, sun, band, dot }) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 304 304"><rect width="304" height="304" fill="${bg}"/>` +
    `<circle cx="${sun[0]}" cy="${sun[1]}" r="${sun[2]}" fill="${sun[3]}"/>` +
    `<rect y="${band[0]}" width="304" height="304" fill="${band[1]}"/>` +
    `<circle cx="${dot[0]}" cy="${dot[1]}" r="${dot[2]}" fill="${dot[3]}"/></svg>`;
  return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
}

/* --- Rendering ------------------------------------------------------------------------------ */

function renderTrack() {
  const track = TRACKS[state.track];
  $('title').textContent = track.title;
  $('artist').textContent = track.artist;
  $('duration').textContent = clock(track.durationMs);
  $('art-img').style.backgroundImage = coverUrl(track.cover);
  $('backdrop').style.backgroundImage = coverUrl(track.cover);
}

function renderPlayback() {
  const track = TRACKS[state.track];
  screen.classList.toggle('playing', state.playing);
  $('position').textContent = clock(state.positionMs);
  $('seek-fill').style.width = `${(state.positionMs / track.durationMs) * 100}%`;
}

function renderVolume() {
  const heard = state.muted ? 0 : state.volume;
  screen.classList.toggle('muted', state.muted);
  screen.classList.toggle('dragging', state.dragging);
  screen.classList.toggle('silent', heard === 0);
  screen.classList.toggle('loud', heard >= 50);
  $('rail-fill').style.height = `${state.volume}%`;
}

function renderUsage() {
  for (const row of $('usage').querySelectorAll('.usage-row')) {
    const percent = USAGE_LEFT[row.dataset.limit];
    const pace = PACE[row.dataset.limit];
    row.querySelector('.usage-value').textContent = `${percent}%`;
    row.querySelector('.usage-fill').style.width = `${percent}%`;
    row.querySelector('.usage-pace').style.left = `${pace}%`;
    row.querySelector('.usage-pace').style.transform = `translateX(-${pace}%)`; // stays on the bar at 0 and 100
  }
}

// 12-hour time with no leading zero and no AM/PM. Only the digits that changed roll in.
function renderClock() {
  const now = new Date();
  const time = `${now.getHours() % 12 || 12}:${String(now.getMinutes()).padStart(2, '0')}`;
  const box = $('clock-time');
  while (box.children.length > time.length) box.lastElementChild.remove();
  [...time].forEach((char, i) => {
    const span = box.children[i] ?? box.appendChild(document.createElement('span'));
    if (span.textContent === char) return;
    span.textContent = char;
    span.classList.toggle('colon', char === ':');
    span.style.animationDelay = `${i * 45}ms`;
    replay(span, 'roll');
  });
  $('clock-date').textContent = now.toLocaleDateString('en-US', { weekday: 'long', month: 'short', day: 'numeric' });
}

function render() {
  renderTrack();
  renderPlayback();
  renderVolume();
}

/* --- Buttons -------------------------------------------------------------------------------- */

// `box` is the button's getBoundingClientRect()
function fingerOn(box, event) {
  return event.clientX >= box.left - SLOP_PX && event.clientX <= box.right + SLOP_PX &&
    event.clientY >= box.top - SLOP_PX && event.clientY <= box.bottom + SLOP_PX;
}

// Like on a phone: a button acts when the finger lifts, and only if it is still on the button.
// Dragging off lets the button go, dragging back presses it again.
function onTap(button, action) {
  let box = null; // set while the finger is down. Measured before the button grows.
  const hold = (event) => button.classList.toggle('pressed', box !== null && fingerOn(box, event));
  button.addEventListener('pointerdown', (event) => {
    box = button.getBoundingClientRect();
    button.setPointerCapture(event.pointerId);
    hold(event);
  });
  button.addEventListener('pointermove', hold);
  button.addEventListener('pointerup', (event) => {
    const tapped = box !== null && fingerOn(box, event);
    box = null;
    hold(event);
    if (tapped) action();
  });
  button.addEventListener('pointercancel', (event) => {
    box = null;
    hold(event);
  });
}

/* --- Player --------------------------------------------------------------------------------- */

function togglePlay() {
  state.playing = !state.playing; // flips at once; the Mac's next spotify.state confirms it
  send('spotify.play_pause');
  render();
}

// direction: +1 next, -1 previous. `auto` is the track ending on its own: nothing was touched.
function changeTrack(direction, auto = false) {
  const restart = direction < 0 && state.positionMs > RESTART_AFTER_MS;
  if (!auto) {
    send(direction > 0 ? 'spotify.next' : 'spotify.prev');
    replay($(direction > 0 ? 'next' : 'prev').firstElementChild, direction > 0 ? 'nudge-next' : 'nudge-prev');
  }
  state.positionMs = 0;
  if (!restart) {
    state.track = (state.track + direction + TRACKS.length) % TRACKS.length;
    replay($('track'), direction > 0 ? 'in-next' : 'in-prev');
    replay($('art-img'), 'fade-in');
  }
  render();
}

// The art is one big button: tap to play or pause, swipe sideways to skip. A swipe may end off
// the art, a tap may not.
function watchArt() {
  const art = $('art');
  let startX = null;
  art.addEventListener('pointerdown', (event) => {
    startX = event.clientX;
    art.setPointerCapture(event.pointerId);
  });
  art.addEventListener('pointerup', (event) => {
    if (startX === null) return;
    const moved = event.clientX - startX;
    startX = null;
    if (moved < -SWIPE_PX) changeTrack(+1);
    else if (moved > SWIPE_PX) changeTrack(-1);
    else if (fingerOn(art.getBoundingClientRect(), event)) togglePlay();
  });
  art.addEventListener('pointercancel', () => { startX = null; });
}

/* --- Volume --------------------------------------------------------------------------------- */

// The drag is relative: the level moves by how far the finger moved, wherever on the rail it
// landed. A stray touch therefore never jumps the volume, and a full sweep of the rail is 0-100.
function watchRail() {
  const zone = $('rail-zone');
  let lastY = null;
  zone.addEventListener('pointerdown', (event) => {
    lastY = event.clientY;
    zone.setPointerCapture(event.pointerId);
    state.dragging = true;
    renderVolume();
  });
  zone.addEventListener('pointermove', (event) => {
    if (lastY === null || event.clientY === lastY) return;
    const railHeight = $('rail').getBoundingClientRect().height; // on-page size, so scaling is fine
    const before = Math.round(state.volume);
    state.volume = clamp(state.volume + ((lastY - event.clientY) / railHeight) * 100, 0, 100);
    lastY = event.clientY;
    if (Math.round(state.volume) !== before) {
      state.muted = false; // moving the level unmutes, like the Mac's volume keys
      send('volume.set', { level: Math.round(state.volume) });
    }
    renderVolume();
  });
  const release = () => {
    lastY = null;
    state.dragging = false;
    renderVolume();
  };
  zone.addEventListener('pointerup', release);
  zone.addEventListener('pointercancel', release);
}

function toggleMute() {
  state.muted = !state.muted;
  send('volume.mute', { muted: state.muted });
  renderVolume();
}

/* --- Macros --------------------------------------------------------------------------------- */

// What each one does is up to the Mac. One with an on and an off flips at once, like play/pause.
function runMacro(button) {
  const params = { id: button.dataset.macro };
  if ('toggle' in button.dataset) params.on = button.classList.toggle('on');
  send('macro.run', params);
}

/* --- Wiring --------------------------------------------------------------------------------- */

function tick() {
  if (state.playing) {
    state.positionMs += TICK_MS;
    if (state.positionMs >= TRACKS[state.track].durationMs) changeTrack(+1, true);
  }
  renderPlayback();
  renderClock();
}

// The screen is 720 board pixels; shrink it (never enlarge) to fit a small window
function fit() {
  const scale = Math.min(1, (innerWidth - 32) / 720, (innerHeight - 150) / 720);
  screen.style.transform = `scale(${scale})`;
  $('fit').style.width = $('fit').style.height = `${720 * scale}px`;
}

onTap($('play'), togglePlay);
onTap($('next'), () => changeTrack(+1));
onTap($('prev'), () => changeTrack(-1));
onTap($('mute'), toggleMute);
for (const button of $('macros').children) onTap(button, () => runMacro(button));
watchArt();
watchRail();
addEventListener('resize', fit);

fit();
renderUsage();
renderClock();
render();
setInterval(tick, TICK_MS);
